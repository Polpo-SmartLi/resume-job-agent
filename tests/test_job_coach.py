import sys
from types import SimpleNamespace

import pytest

import job_coach
from job_recommendation import Match
from ncss_jobs import Posting


def _install_fake_langchain(monkeypatch, raw_diagnosis):
    class FakeStructuredModel:
        def invoke(self, _messages):
            return raw_diagnosis

    class FakeChatOpenAI:
        def __init__(self, **_kwargs):
            pass

        def with_structured_output(self, _schema, method="function_calling"):
            return FakeStructuredModel()

    monkeypatch.setitem(sys.modules, "langchain_openai", SimpleNamespace(ChatOpenAI=FakeChatOpenAI))


def test_diagnose_job_grounded_and_filters_fabricated_items(monkeypatch):
    resume = (
        "核心技能：精通 Python 与 FastAPI 微服务开发，\n"
        "使用 PostgreSQL + pgvector 构建 RAG 问答系统。"
    )
    job = Posting(
        title="AI 应用后端工程师",
        company="示例科技",
        location="上海",
        description="负责 FastAPI 后端服务研发与 RAG 检索优化，需具备 Kubernetes 经验。",
        url="https://example.com/jobs/1",
    )
    match = Match(
        job_number=1,
        score=86,
        resume_evidence="精通 Python 与 FastAPI 微服务开发",
        reason="后端与 RAG 经验匹配",
        pending="Kubernetes 生产经验",
    )

    fake_raw = job_coach.JobDiagnosis(
        summary="核心后端与 RAG 栈高度匹配，建议面试前补齐 K8s 基础概念。",
        strengths=[
            job_coach.MatchedStrength(
                requirement="FastAPI 后端服务研发",
                resume_evidence="精通 Python 与 FastAPI 微服务开发",
                explanation="具备直接相关的框架开发经验",
            ),
            job_coach.MatchedStrength(
                requirement="千万级高并发架构",
                resume_evidence="主导千万级 QPS 网关重构",  # fabricated -> must drop
                explanation="幻觉测试",
            ),
        ],
        gaps=[
            job_coach.SkillGap(
                requirement="Kubernetes 经验",
                severity="高",
                action_advice="梳理 Docker 到 K8s Deployment 的部署映射并在面试中坦诚说明学习进度",
            )
        ],
        rewrites=[
            job_coach.ResumeRewrite(
                original_excerpt="使用 PostgreSQL + pgvector 构建 RAG 问答系统",
                suggested_rewrite="基于 PostgreSQL 与 pgvector 实现企业知识库 RAG 检索问答系统，支撑核心业务查询。",
                rationale="在不虚构数据的前提下增强后端工程表达",
            ),
            job_coach.ResumeRewrite(
                original_excerpt="曾获 ACM 区域赛金牌",  # fabricated -> must drop
                suggested_rewrite="ACM 金牌得主",
                rationale="幻觉测试",
            ),
        ],
        interview_questions=[
            job_coach.InterviewQuestion(
                question="请介绍你的 RAG 系统是如何设计检索与排序流程的？",
                focus_area="RAG 架构",
                answer_angle="结合 pgvector 检索与 FastAPI 接口延迟优化作答",
                resume_evidence="使用 PostgreSQL + pgvector 构建 RAG 问答系统",
            ),
            job_coach.InterviewQuestion(
                question="你在开源社区主导过哪些项目？",
                focus_area="开源贡献",
                answer_angle="如实说明个人项目实践",
                resume_evidence="PyTorch 核心维护者",  # fabricated -> cleared to ""
            ),
        ],
        outreach_message_zh="您好，我熟悉 Python、FastAPI 与 RAG 系统开发，看到贵司 AI 应用后端岗位非常契合，期待交流。",
        outreach_message_en="Hi, I specialize in Python, FastAPI, and RAG systems and would love to discuss your AI Backend Engineer role.",
    )
    _install_fake_langchain(monkeypatch, fake_raw)

    result = job_coach.diagnose_job(resume, job, match, api_key="test-key")
    assert result.has_full_jd is True
    assert result.dropped_ungrounded_strengths == 1
    assert result.dropped_ungrounded_rewrites == 1
    assert len(result.diagnosis.strengths) == 1
    assert result.diagnosis.gaps[0].severity == "high"
    assert len(result.diagnosis.rewrites) == 1
    assert len(result.diagnosis.interview_questions) == 2
    assert result.diagnosis.interview_questions[1].resume_evidence == ""
    assert any("原文防幻觉校验" in w for w in result.warnings)


def test_diagnose_job_missing_jd_adds_conservative_warning(monkeypatch):
    resume = "熟悉嵌入式 C++ 与 FreeRTOS 固件开发。"
    job = Posting(
        title="嵌入式软件工程师",
        company="示例智造",
        location="杭州",
        description="",
        url="https://example.com/jobs/2",
    )
    fake_raw = job_coach.JobDiagnosis(
        summary="仅凭职位名称判断方向相近，完整要求待确认。",
        strengths=[],
        gaps=[],
        rewrites=[],
        interview_questions=[],
    )
    _install_fake_langchain(monkeypatch, fake_raw)

    result = job_coach.diagnose_job(resume, job, api_key="test-key")
    assert result.has_full_jd is False
    assert any("缺少完整 JD" in w for w in result.warnings)


def test_diagnose_job_requires_api_key(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    job = Posting("后端", "示例", "上海", "JD", "https://example.com/3")
    with pytest.raises(RuntimeError, match="API 密钥"):
        job_coach.diagnose_job("熟悉 Python", job, api_key=None)
