import csv
from datetime import datetime, timezone
import io

from export_utils import export_results_csv, export_results_markdown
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
