import csv
from datetime import datetime, timezone
import io

from export_utils import export_diagnosis_markdown, export_results_csv, export_results_markdown
from job_coach import DiagnosisResult, InterviewQuestion, JobDiagnosis, MatchedStrength, ResumeRewrite, SkillGap
from job_recommendation import CareerDirection, Match
from ncss_jobs import Posting


def _sample_data():
    careers = [CareerDirection(title="后端研发工程师", reason="具备 FastAPI 经验", resume_evidence="熟悉 FastAPI")]
    roles = ["Python", "后端"]
    fetched_at = datetime(2026, 12, 6, 4, 0, tzinfo=timezone.utc)
    ranked = [
        (
            Posting("Python 工程师", "示例科技, Inc.", "上海", "负责后端服务", "https://example.com/job/1", "24365"),
            Match(job_number=1, score=92, resume_evidence="熟悉 FastAPI", reason="技能高度契合", pending="到岗时间"),
        )
    ]
    return careers, roles, fetched_at, ranked


def test_export_results_markdown_bilingual():
    careers, roles, fetched_at, ranked = _sample_data()
    zh_md = export_results_markdown(careers, roles, "上海", fetched_at, ranked, language="中文")
    assert "# 求职岗位推荐报告" in zh_md
    assert "Python 工程师 — 示例科技, Inc. (92/100)" in zh_md
    assert "https://example.com/job/1" in zh_md

    en_md = export_results_markdown(careers, roles, "上海", fetched_at, ranked, language="English")
    assert "# Job Search Recommendations" in en_md
    assert "Recommended Jobs (1)" in en_md


def test_export_results_csv_utf8_sig_and_escaping():
    _careers, _roles, _fetched_at, ranked = _sample_data()
    raw_bytes = export_results_csv(ranked, language="中文")
    assert raw_bytes.startswith(b"\xef\xbb\xbf")

    rows = list(csv.reader(io.StringIO(raw_bytes.decode("utf-8-sig"))))
    assert rows[0][0] == "匹配分"
    assert rows[1][0] == "92"
    assert rows[1][2] == "示例科技, Inc."
    assert rows[1][5] == "是"


def test_export_diagnosis_markdown_bilingual():
    job = Posting("Python 工程师", "示例科技", "上海", "负责 FastAPI 服务", "https://example.com/job/1", "24365")
    match = Match(job_number=1, score=90, resume_evidence="熟悉 FastAPI", reason="匹配", pending="")
    diag_result = DiagnosisResult(
        diagnosis=JobDiagnosis(
            summary="整体匹配度高。",
            strengths=[MatchedStrength(requirement="FastAPI", resume_evidence="熟悉 FastAPI", explanation="直接匹配")],
            gaps=[SkillGap(requirement="K8s", severity="medium", action_advice="补充容器编排基础")],
            rewrites=[ResumeRewrite(original_excerpt="熟悉 FastAPI", suggested_rewrite="熟练使用 FastAPI 构建高并发接口", rationale="突出工程产出")],
            interview_questions=[InterviewQuestion(question="如何做异步校验？", focus_area="并发", answer_angle="结合项目回答", resume_evidence="熟悉 FastAPI")],
            outreach_message_zh="您好，我想申请该岗位。",
            outreach_message_en="Hello, I would like to apply for this role.",
        ),
        has_full_jd=True,
    )

    zh_md = export_diagnosis_markdown(job, match, diag_result, language="中文")
    assert "# 单岗深度诊断与简历定制报告" in zh_md
    assert "90/100" in zh_md
    assert "[中] K8s" in zh_md
    assert "您好，我想申请该岗位。" in zh_md

    en_md = export_diagnosis_markdown(job, match, diag_result, language="English")
    assert "# Job Deep Diagnosis & Tailoring Report" in en_md
    assert "[Medium] K8s" in en_md
    assert "Hello, I would like to apply for this role." in en_md
