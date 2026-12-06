from types import SimpleNamespace

from additional_sources import regional_source
from company_jobs import CompanyJobs, postings_from_pages, public_url
import ncss_jobs


def test_resolve_area_optional_match_and_soft_fallback(monkeypatch):
    monkeypatch.setattr(ncss_jobs, "area_codes", lambda: {"北京市": "110000", "上海市": "310000"})

    code, warning = ncss_jobs.resolve_area_optional(["北京"])
    assert code == "110000"
    assert warning == ""

    fallback_code, fallback_warning = ncss_jobs.resolve_area_optional(["火星市"])
    assert fallback_code == ""
    assert "火星市" in fallback_warning
    assert "不限城市" in fallback_warning


def test_job_description_html_parser():
    html = (
        "<html><body><div class='other'>忽略内容</div>"
        "<div class='mainContent-geshi'><p>岗位职责：负责算法研发。</p>"
        "<li>熟悉 Python 和 C++</li></div></body></html>"
    )
    parser = ncss_jobs.JobDescription()
    parser.feed(html)
    parser.close()
    text = "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())
    assert "岗位职责：负责算法研发。" in text
    assert "熟悉 Python 和 C++" in text
    assert "忽略内容" not in text


def test_regional_source_aliases():
    assert regional_source(["深圳市"]) == ("广东公共招聘", "ggfw.hrss.gd.gov.cn")
    assert regional_source(["Shanghai"]) == ("乐业上海", "jobs.rsj.sh.gov.cn")
    assert regional_source(["成都市"]) is None


def test_public_url_security_boundaries():
    assert public_url("https://jobs.example.com/a/b#section") == "https://jobs.example.com/a/b"
    assert public_url("http://jobs.example.com/a/b") is None
    assert public_url("https://user:pass@jobs.example.com/a") is None
    assert public_url("https://jobs.example.com:8443/a") is None


def test_postings_from_pages_enforces_grounding_and_links():
    page_md = (
        "## **后端开发工程师**\n"
        "公司：**云图科技**\n"
        "地点：北京\n"
        "职责：负责分布式后端接口研发与性能调优。\n"
        "[投递链接](https://careers.yuntu.example/jobs/101)\n"
    )
    pages = [("云图科技", "https://careers.yuntu.example/list", page_md)]
    extracted = CompanyJobs(jobs=[
        {
            "page_number": 1,
            "company": "云图科技",
            "title": "后端开发工程师",
            "location": "北京",
            "description": "负责分布式后端接口研发与性能调优",
            "link": "https://careers.yuntu.example/jobs/101",
        },
        {
            # External unlinked URL must be rejected.
            "page_number": 1,
            "company": "云图科技",
            "title": "后端开发工程师",
            "location": "北京",
            "description": "负责分布式后端接口研发与性能调优",
            "link": "https://evil.example/phish",
        },
        "not-a-job-object",
    ])
    postings, malformed = postings_from_pages(pages, extracted, ["北京"], "企业招聘页待核实", 6)
    assert malformed == 1
    assert len(postings) == 1
    assert postings[0].url == "https://careers.yuntu.example/jobs/101"
