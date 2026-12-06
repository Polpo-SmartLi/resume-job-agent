import json
import sys
from types import SimpleNamespace

from agent_trace import RunTelemetry
import job_compare_chat
import job_recommendation
import ncss_jobs
from ncss_jobs import Posting
from resume_parser import extract_resume_from_file
from resume_tailor import (
    apply_verified_rewrites,
    build_tailored_resume_docx,
    build_tailored_resume_markdown,
)


def _install_fake_langchain(monkeypatch, handler):
    class FakeStructuredModel:
        def __init__(self, schema):
            self.schema = schema

        def invoke(self, messages):
            return handler(self.schema, messages)

    class FakeChatOpenAI:
        def __init__(self, **kwargs):
            self.model_name = kwargs.get("model", "deepseek-flash")

        def with_structured_output(self, schema, method="function_calling"):
            return FakeStructuredModel(schema)

        def invoke(self, messages):
            return handler("plain_chat", messages)

    monkeypatch.setitem(sys.modules, "langchain_openai", SimpleNamespace(ChatOpenAI=FakeChatOpenAI))


def test_ncss_metadata_and_filter_passthrough(monkeypatch):
    assert ncss_jobs._format_salary(6.0, 10.0) == "6K-10K/月"
    assert ncss_jobs._format_salary(8.0, 0) == "8K+/月"
    assert ncss_jobs._format_salary(0, 0) == ""
    assert ncss_jobs._format_epoch_ms(1793948461000).startswith("2026-")

    captured_params = []

    def fake_get(path, params=None, retries=2):
        if path == ncss_jobs.LIST_PATH:
            captured_params.append(params)
            return json.dumps({
                "flag": True,
                "data": {
                    "list": [{
                        "jobId": "job123",
                        "jobName": "AI 实习生",
                        "recName": "示例公司",
                        "areaCodeName": "上海",
                        "lowMonthPay": 4.0,
                        "highMonthPay": 6.0,
                        "degreeName": "本科及以上",
                        "publishDate": 1793948461000,
                    }]
                },
            })
        return "<div class='mainContent-geshi'><p>负责模型评测。</p></div>"

    monkeypatch.setattr(ncss_jobs, "resolve_area_optional", lambda _c: ("310100", ""))
    monkeypatch.setattr(ncss_jobs, "get", fake_get)

    postings, failed, _warnings = ncss_jobs.search_ncss_with_warnings(
        ["AI"], ["上海"], job_type="03", degree_code="31"
    )
    assert failed == 0
    assert captured_params[0]["jobType"] == "03"
    assert captured_params[0]["degreeCode"] == "31"
    assert postings[0].salary == "4K-6K/月"
    assert postings[0].degree == "本科及以上"
    assert postings[0].published_at.startswith("2026-")


def test_multi_step_agent_loop_and_telemetry_trace(monkeypatch):
    resume = "熟悉 Python 与后端开发，具备 FastAPI 项目经验。"

    def model_handler(schema, _messages):
        if schema is job_recommendation.SearchPlan:
            return job_recommendation.SearchPlan(careers=[], roles=["冷门词"], city_aliases=[])
        if schema is job_recommendation.RefinedQueries:
            return job_recommendation.RefinedQueries(roles=["Python"], reason="首轮仅命中1条，补充通用词")
        if schema is job_recommendation.Rankings:
            return job_recommendation.Rankings(matches=[
                job_recommendation.Match(
                    job_number=1, score=85, resume_evidence="熟悉 Python 与后端开发", reason="匹配"
                ),
                job_recommendation.Match(
                    job_number=2, score=80, resume_evidence="具备 FastAPI 项目经验", reason="匹配"
                ),
            ])
        raise AssertionError(f"Unexpected schema: {schema}")

    _install_fake_langchain(monkeypatch, model_handler)

    calls = []

    def fake_ncss(keywords, cities):
        calls.append((list(keywords), list(cities)))
        if keywords == ["冷门词"] and cities == ["合肥"]:
            return [Posting("岗位1", "公司A", "合肥", "Python", "https://ncss.cn/1")], 0, []
        if keywords == ["Python"] and cities == ["合肥"]:
            return [Posting("岗位1", "公司A", "合肥", "Python", "https://ncss.cn/1")], 0, []
        return [Posting("岗位2", "公司B", "北京", "FastAPI", "https://ncss.cn/2")], 0, []

    monkeypatch.setattr(job_recommendation, "search_ncss_with_warnings", fake_ncss)
    telemetry = RunTelemetry()

    _careers, _roles, _failed, results, _details, warning, _visits = job_recommendation.recommend_jobs(
        resume,
        "合肥",
        api_key="test-key",
        max_agent_steps=3,
        telemetry=telemetry,
    )
    assert len(calls) == 3
    assert calls[2][1] == []  # Step 3 expanded nationwide
    assert "扩展至全国范围" in warning
    assert len(results) == 2

    steps, stats = telemetry.snapshot()
    assert stats.llm_calls >= 3
    assert [s.phase for s in steps] == ["plan", "fetch", "agent_loop", "agent_loop", "rank"]


def test_compare_jobs_and_scoped_chat(monkeypatch):
    resume = "精通 Python、FastAPI 与 PostgreSQL，有微服务上线经验。"

    def model_handler(schema, _messages):
        if schema is job_compare_chat.JobComparison:
            return job_compare_chat.JobComparison(
                overall_recommendation="优先投递岗位 A。",
                priority_order=["后端 - 公司A", "全栈 - 公司B"],
                rows=[
                    job_compare_chat.ComparisonRow(
                        job_label="后端 - 公司A",
                        tech_fit="极高",
                        gap_effort="低",
                        growth_signal="核心业务线",
                        recommended_action="立即投递",
                        resume_evidence="精通 Python、FastAPI 与 PostgreSQL",
                    ),
                    job_compare_chat.ComparisonRow(
                        job_label="全栈 - 公司B",
                        tech_fit="中",
                        gap_effort="中",
                        growth_signal="跨端培养",
                        recommended_action="备选",
                        resume_evidence="主导千万级前端框架研发",  # fabricated -> cleared
                    ),
                ],
                key_tradeoffs=["公司A技术栈更垂直"],
            )
        if schema == "plain_chat":
            return SimpleNamespace(content="建议优先投递公司A，因为你具备 FastAPI 与 PostgreSQL 实战经历。")
        raise AssertionError(f"Unexpected schema: {schema}")

    _install_fake_langchain(monkeypatch, model_handler)
    pairs = [
        (Posting("后端", "公司A", "上海", "FastAPI", "https://example.com/a"), job_recommendation.Match(job_number=1, score=90, resume_evidence="精通 Python", reason="匹配")),
        (Posting("全栈", "公司B", "上海", "React", "https://example.com/b"), job_recommendation.Match(job_number=2, score=75, resume_evidence="精通 Python", reason="备选")),
    ]
    comp = job_compare_chat.compare_jobs(resume, pairs, api_key="test-key")
    assert comp.dropped_ungrounded_evidence == 1
    assert comp.comparison.rows[0].resume_evidence != ""
    assert comp.comparison.rows[1].resume_evidence == ""

    reply = job_compare_chat.answer_job_question(
        resume, pairs, "哪个最适合我？", history=[("user", "你好")], api_key="test-key"
    )
    assert "公司A" in reply


def test_tailor_resume_apply_and_docx_roundtrip():
    resume = "# 张三\n- 熟悉 Python\n与 FastAPI 开发。\n- 了解 Docker。"
    rewrites = [
        SimpleNamespace(
            original_excerpt="熟悉 Python 与 FastAPI 开发。",
            suggested_rewrite="精通 Python 与 FastAPI 高并发微服务开发。",
        )
    ]
    tailored, applied, unapplied = apply_verified_rewrites(resume, rewrites)
    assert applied == 1
    assert not unapplied
    assert "精通 Python 与 FastAPI 高并发微服务开发。" in tailored
    assert "了解 Docker。" in tailored

    job = Posting("后端工程师", "示例科技", "上海", "JD", "https://example.com/1")
    md_text = build_tailored_resume_markdown(tailored, job, applied)
    assert "示例科技" in md_text
    docx_bytes = build_tailored_resume_docx(tailored, job)
    extracted = extract_resume_from_file(docx_bytes, "tailored.docx")
    assert "精通 Python 与 FastAPI 高并发微服务开发。" in extracted.text
