"""Deterministic offline evaluation suite for grounding, parsing, tailoring, and coach filtering."""

from io import BytesIO
from pathlib import Path
import sys

from docx import Document

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from job_coach import (  # noqa: E402
    InterviewQuestion,
    JobDiagnosis,
    MatchedStrength,
    ResumeRewrite,
    SkillGap,
    _verify_diagnosis,
)
from resume_parser import extract_resume_from_file  # noqa: E402
from resume_tailor import apply_verified_rewrites, build_tailored_resume_docx  # noqa: E402
from ncss_jobs import Posting  # noqa: E402
from text_grounding import PreparedText, is_grounded  # noqa: E402


def eval_grounding() -> tuple[int, int]:
    resume = (
        "教育背景：示例大学 软件工程 硕士\n"
        "核心技能：精通 Python\n与 FastAPI 微服务，熟悉 PyTorch 与 ROS2 开发（延迟降低35%）。\n"
        "项目经历：基于 **PostgreSQL** 和 [pgvector](https://example.com) 构建企业 RAG 问答系统。"
    )
    prepared = PreparedText.from_source(resume)
    positives = [
        "精通 Python 与 FastAPI 微服务",
        "熟悉PyTorch与ROS2开发(延迟降低 35%)",
        "基于 PostgreSQL 和 pgvector 构建企业 RAG 问答系统",
        "示例大学 软件工程 硕士",
    ]
    negatives = [
        "",
        " ",
        "P",
        "，。",
        "主导千万级 QPS 微服务网关",
        "精通 Java SpringCloud 与 Kubernetes",
        "曾获 ACM 世界总决赛金牌",
        "拥有 8 年自动驾驶量产经验",
    ]
    tp = sum(1 for item in positives if is_grounded(item, prepared))
    fp = sum(1 for item in negatives if is_grounded(item, prepared))
    assert tp == len(positives), f"Grounding recall regression: {tp}/{len(positives)}"
    assert fp == 0, f"Grounding false positives detected: {fp}"
    return tp, len(positives) + len(negatives)


def eval_multi_format_parsing() -> int:
    doc = Document()
    doc.add_paragraph("测试候选人")
    table = doc.add_table(rows=2, cols=2)
    merged = table.cell(0, 0).merge(table.cell(0, 1))
    merged.text = "合并表头摘要"
    table.cell(1, 0).text = "技能"
    table.cell(1, 1).text = "Python / FastAPI"
    buf = BytesIO()
    doc.save(buf)

    cases = [
        ("cv.docx", buf.getvalue(), "Python / FastAPI"),
        ("cv.txt", "熟悉嵌入式 C++ 与 RTOS".encode("gb18030"), "嵌入式"),
        ("cv.md", "# 简历\n- 熟悉 **LangChain**".encode("utf-8"), "LangChain"),
    ]
    for name, raw, expected in cases:
        res = extract_resume_from_file(raw, name)
        assert expected in res.text, f"Missing expected text in {name}"
        assert res.text.count("合并表头摘要") <= 1, f"Merged table duplicate in {name}"
    return len(cases)


def eval_coach_anti_hallucination_and_tailor() -> tuple[int, int]:
    resume = "熟悉 Python 与 FastAPI 微服务研发。\n使用 pgvector 构建问答系统。"
    raw = JobDiagnosis(
        summary="匹配后端开发要求。",
        strengths=[
            MatchedStrength(requirement="Python", resume_evidence="熟悉 Python 与 FastAPI 微服务研发", explanation="匹配"),
            MatchedStrength(requirement="K8s", resume_evidence="主导千节点 K8s 调度", explanation="幻觉"),
        ],
        gaps=[SkillGap(requirement="K8s", severity="高", action_advice="补充容器编排实践")],
        rewrites=[
            ResumeRewrite(
                original_excerpt="使用 pgvector 构建问答系统",
                suggested_rewrite="基于 pgvector 向量检索搭建企业知识库问答系统",
                rationale="聚焦检索关键词",
            ),
            ResumeRewrite(
                original_excerpt="发表过顶会论文",
                suggested_rewrite="CVPR 一作论文",
                rationale="幻觉",
            ),
        ],
        interview_questions=[
            InterviewQuestion(
                question="介绍问答系统架构",
                focus_area="RAG",
                answer_angle="结合 pgvector 回答",
                resume_evidence="使用 pgvector 构建问答系统",
            )
        ],
    )
    verified = _verify_diagnosis(raw, resume, has_full_jd=True)
    assert verified.dropped_ungrounded_strengths == 1
    assert verified.dropped_ungrounded_rewrites == 1
    assert len(verified.diagnosis.strengths) == 1
    assert len(verified.diagnosis.rewrites) == 1

    tailored_text, applied, unapplied = apply_verified_rewrites(resume, verified.diagnosis.rewrites)
    assert applied == 1 and not unapplied
    assert "基于 pgvector 向量检索搭建企业知识库问答系统" in tailored_text

    job = Posting("AI 后端工程师", "示例科技", "上海", "JD", "https://example.com/1")
    docx_bytes = build_tailored_resume_docx(tailored_text, job)
    roundtrip = extract_resume_from_file(docx_bytes, "tailored.docx")
    assert "基于 pgvector 向量检索搭建企业知识库问答系统" in roundtrip.text
    return verified.dropped_ungrounded_strengths + verified.dropped_ungrounded_rewrites, applied


def main() -> None:
    tp, total_grounding = eval_grounding()
    parsed_count = eval_multi_format_parsing()
    blocked, applied = eval_coach_anti_hallucination_and_tailor()
    print(f"[EVAL] Grounding benchmark: {total_grounding}/{total_grounding} exact (TP={tp}, FP=0)")
    print(f"[EVAL] Multi-format parsing: {parsed_count}/{parsed_count} passed")
    print(f"[EVAL] Coach anti-hallucination blocked={blocked}, tailored_applied={applied}, DOCX round-trip=OK")
    print("[EVAL] ALL BENCHMARKS PASSED")


if __name__ == "__main__":
    main()
