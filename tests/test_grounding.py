from company_jobs import ground
from text_grounding import PreparedText, is_grounded, normalize_evidence


def test_exact_and_pdf_line_wrap_grounding():
    resume = (
        "核心技能：熟练掌握 Python\n开发与 FastAPI 微服务，\n"
        "具备 LLM Agent 编排\n与 RAG 工程落地经验。"
    )
    assert is_grounded("熟练掌握 Python 开发与 FastAPI 微服务", resume)
    assert is_grounded("具备 LLM Agent 编排与 RAG 工程落地经验", resume)


def test_cjk_ascii_spacing_and_punctuation_variants():
    resume = "主导基于PyTorch和ROS2的机器人控制算法优化（延迟降低35%）。"
    prepared = PreparedText.from_source(resume)
    assert is_grounded("基于 PyTorch 和 ROS2 的机器人控制算法优化 (延迟降低 35%)", prepared)


def test_markdown_noise_in_company_page_grounding():
    page_markdown = (
        "### **高级 Python 后端工程师**\n"
        "- 所属公司：[星海智联科技](https://careers.example.com/about)\n"
        "- 工作地点：**上海 / 浦东新区**\n"
        "- 岗位职责：负责高并发 `FastAPI` 服务设计与数据库调优。\n"
    )
    assert ground("星海智联科技", page_markdown)
    assert ground("高级 Python 后端工程师", page_markdown)
    assert ground("负责高并发 FastAPI 服务设计与数据库调优", page_markdown)


def test_rejects_fabricated_empty_or_trivial_snippets():
    resume = "熟悉 Python 与 SQL 数据分析，参与过推荐系统项目。"
    assert not is_grounded("", resume)
    assert not is_grounded("   ", resume)
    assert not is_grounded("，。；", resume)
    assert not is_grounded("P", resume)
    assert not is_grounded("熟悉 Java 与 Kubernetes 集群运维", resume)
    assert normalize_evidence("  Python  Data ") == "python data"
