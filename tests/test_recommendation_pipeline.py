import sys
import threading
from types import SimpleNamespace

import job_recommendation
from ncss_jobs import Posting


def _install_fake_langchain(monkeypatch, handler):
    class FakeStructuredModel:
        def __init__(self, schema):
            self.schema = schema

        def invoke(self, messages):
            return handler(self.schema, messages)

    class FakeChatOpenAI:
        def __init__(self, **_kwargs):
            pass

        def with_structured_output(self, schema, method="function_calling"):
            return FakeStructuredModel(schema)

    monkeypatch.setitem(sys.modules, "langchain_openai", SimpleNamespace(ChatOpenAI=FakeChatOpenAI))


def test_agentic_query_refinement_when_first_pass_empty(monkeypatch):
    resume = "硕士研究生，熟悉 Python、FastAPI 与大模型应用开发。"

    def model_handler(schema, _messages):
        if schema is job_recommendation.SearchPlan:
            return job_recommendation.SearchPlan(
                careers=[
                    job_recommendation.CareerDirection(
                        title="AI 应用开发工程师",
                        reason="具备大模型应用开发经验",
                        resume_evidence="熟悉 Python、FastAPI 与大模型应用开发",
                    )
                ],
                roles=["冷门专用词"],
                city_aliases=["Shanghai"],
            )
        if schema is job_recommendation.RefinedQueries:
            return job_recommendation.RefinedQueries(roles=["Python"], reason="放宽搜索词")
        if schema is job_recommendation.Rankings:
            return job_recommendation.Rankings(matches=[
                job_recommendation.Match(
                    job_number=1,
                    score=88,
                    resume_evidence="熟悉 Python、FastAPI 与大模型应用开发",
                    reason="技术栈高度匹配",
                    pending="",
                )
            ])
        raise AssertionError(f"Unexpected schema: {schema}")

    _install_fake_langchain(monkeypatch, model_handler)

    calls = []

    def fake_ncss(keywords, _cities):
        calls.append(list(keywords))
        if keywords == ["冷门专用词"]:
            return [], 0, []
        return [Posting("Python 开发", "未来科技", "上海", "熟悉 FastAPI 与大模型开发", "https://ncss.cn/1")], 0, []

    monkeypatch.setattr(job_recommendation, "search_ncss_with_warnings", fake_ncss)

    main_thread_id = threading.get_ident()
    progress_events = []

    def on_progress(stage, msg):
        assert threading.get_ident() == main_thread_id
        progress_events.append((stage, msg))

    careers, roles, failed, results, details, warning, visits = job_recommendation.recommend_jobs(
        resume,
        "上海",
        api_key="test-key",
        progress_callback=on_progress,
    )

    assert calls == [["冷门专用词"], ["Python"]]
    assert "Python" in roles
    assert "自动调整搜索词" in warning
    assert len(results) == 1
    assert results[0][1].score == 88
    assert progress_events[0][0] == "plan"
    assert progress_events[-1][0] == "done"
    assert failed == 0
    assert visits == []
    assert len(details) == 1


def test_batched_ranking_cross_source_dedup_and_global_sort(monkeypatch):
    resume = "熟悉 Python、FastAPI、Redis 与机器学习工程部署。"

    def model_handler(schema, messages):
        if schema is job_recommendation.SearchPlan:
            return job_recommendation.SearchPlan(
                careers=[],
                roles=["Python"],
                city_aliases=[],
            )
        if schema is job_recommendation.Rankings:
            human_prompt = messages[1][1]
            batch_lines = [line for line in human_prompt.splitlines() if ". " in line and " | " in line]
            matches = []
            for idx, line in enumerate(batch_lines, start=1):
                # Give higher scores to later job indices to verify global sorting across batches.
                score = 60 + idx * 3 if "企业站" not in line else 95
                matches.append(
                    job_recommendation.Match(
                        job_number=idx,
                        score=min(100, score),
                        resume_evidence="熟悉 Python、FastAPI、Redis",
                        reason=f"匹配条目 {idx}",
                        pending="",
                    )
                )
            return job_recommendation.Rankings(matches=matches)
        raise AssertionError(f"Unexpected schema: {schema}")

    _install_fake_langchain(monkeypatch, model_handler)

    ncss_postings = [
        Posting(f"Python 工程师 {i}", f"公司{i}", "北京", f"熟悉 Python 与 Redis，岗位 {i}", f"https://ncss.cn/{i}")
        for i in range(1, 13)
    ]
    # Add a duplicate of 公司1 with shorter JD in guopin, plus a unique guopin job.
    guopin_postings = [
        Posting("Python 工程师 1", "公司1", "北京", "", "https://iguopin.com/dup"),
        Posting("企业站AI工程师", "企业站公司", "北京", "大模型应用与 FastAPI", "https://iguopin.com/unique"),
    ]

    monkeypatch.setattr(job_recommendation, "search_ncss_with_warnings", lambda _r, _c: (ncss_postings, 0, []))
    monkeypatch.setattr(job_recommendation, "search_platform", lambda _s, _r, _c, _k, _e: (guopin_postings, ""))

    _careers, _roles, _failed, results, details, warning, _visits = job_recommendation.recommend_jobs(
        resume,
        "北京",
        api_key="test-key",
        include_guopin=True,
    )

    assert warning == ""
    # 12 from 24365 + 1 unique from guopin = 13 total after dedup.
    assert len(details) == 13
    assert len(results) == 13
    # Duplicate 公司1 kept the non-empty 24365 JD.
    company1_job = next(job for job, _m in results if job.company == "公司1")
    assert "熟悉 Python 与 Redis" in company1_job.description
    # Global sort order descending by score.
    scores = [match.score for _job, match in results]
    assert scores == sorted(scores, reverse=True)
    assert results[0][0].title == "企业站AI工程师"
    assert results[0][1].score == 95
