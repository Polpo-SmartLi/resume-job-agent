import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256

from dotenv import load_dotenv
import streamlit as st
from pypdf.errors import PdfReadError

from agent_trace import RunTelemetry
from export_utils import export_diagnosis_markdown, export_results_csv, export_results_markdown
from job_coach import diagnose_job
from job_compare_chat import answer_job_question, compare_jobs
from job_recommendation import recommend_jobs
from ncss_jobs import DEGREE_OPTIONS, JOB_TYPE_OPTIONS
from resume_parser import extract_resume_from_file
from resume_tailor import (
    apply_verified_rewrites,
    build_tailored_resume_docx,
    build_tailored_resume_markdown,
)
from tracker_store import TRACKER_STATUSES, TrackerStore, make_job_key

load_dotenv(override=False)

language = st.radio("语言 / Language", ["中文", "English"], horizontal=True, key="ui_language")

source_names = {
    "24365": "24365", "国聘": "Guopin", "北京公共就业": "Beijing Public Employment",
    "乐业上海": "Shanghai Public Employment", "广东公共招聘": "Guangdong Public Recruitment",
    "浙江人才网": "Zhejiang Talent Network", "江苏公共就业": "Jiangsu Public Employment",
    "企业招聘页待核实": "Employer career site (unverified)",
}

job_type_en = {
    "": "All types", "01": "Full-time", "03": "Internship", "02": "Part-time",
}
degree_en = {
    "": "Any degree", "41": "Associate+", "31": "Bachelor+", "11": "Master+", "01": "PhD+",
}
tracker_status_en = {
    "待投递": "To apply",
    "已投递": "Applied",
    "笔面试中": "Interviewing",
    "Offer": "Offer",
    "已归档": "Archived",
}

city_names = {
    "不限城市": "Any city", "北京": "Beijing", "上海": "Shanghai",
    "深圳": "Shenzhen", "杭州": "Hangzhou", "广州": "Guangzhou",
    "成都": "Chengdu", "南京": "Nanjing", "武汉": "Wuhan",
    "苏州": "Suzhou", "西安": "Xi’an", "自定义城市": "Other city",
}


def tr(chinese, english):
    return english if language == "English" else chinese


st.title(tr("求职投递助手", "Job Search Assistant"))

tracker = TrackerStore()
tab_search, tab_tracker = st.tabs([
    tr("岗位检索与智能辅导", "Job Search & AI Coach"),
    tr("投递追踪看板", "Application Tracker"),
])

with tab_search:
    resume = st.file_uploader(
        tr("上传原始简历（支持 PDF / DOCX / TXT / MD）", "Upload your résumé (PDF / DOCX / TXT / MD)"),
        type=["pdf", "docx", "txt", "md"],
        key="resume_upload",
    )

    if resume is None:
        st.info(tr(
            "请先上传一份简历文件（支持 PDF、DOCX、TXT 或 Markdown）；也可以直接切换到「投递追踪看板」查看已收藏岗位。",
            "Upload a résumé file (PDF, DOCX, TXT, or Markdown) to start, or open the Application Tracker tab.",
        ))
    else:
        st.success(tr(f"已选择简历：{resume.name}", f"Selected résumé: {resume.name}"))

        resume_bytes = resume.getvalue()
        resume_text = ""

        try:
            extraction = extract_resume_from_file(resume_bytes, resume.name)
            resume_text = extraction.text
        except (PdfReadError, OSError, ValueError) as error:
            st.warning(tr(f"无法读取这份简历文件：{error}", f"Could not read this résumé file: {error}"))
        else:
            if resume_text:
                st.success(tr(
                    f"已读取 {extraction.file_type.upper()} 简历文字，共 {len(resume_text)} 个字符。",
                    f"Extracted {len(resume_text)} characters from the {extraction.file_type.upper()} résumé.",
                ))
                for parse_warning in extraction.warnings:
                    st.warning(tr(parse_warning, "Low extracted text volume; verify content if this is a scanned file."))
            else:
                st.info(tr(
                    "没有提取到文字。如果是扫描版 PDF，请上传带文本层的 PDF 或 DOCX/TXT 文件。",
                    "No text was found. If this is a scanned PDF, upload a PDF with selectable text or a DOCX/TXT file.",
                ))

        st.subheader(tr("根据简历找岗位", "Find jobs from your résumé"))
        with st.expander(tr("API 与模型配置", "API & model settings")):
            st.caption(tr(
                "密钥仅用于当前网页会话，关闭会话后需要重新填写；也可通过项目根目录 .env 配置 DEEPSEEK_API_KEY。",
                "Your key is saved for this session, or you can configure DEEPSEEK_API_KEY in .env.",
            ))
            if st.session_state.get("deepseek_api_key"):
                st.success(tr("已保存当前会话的 DeepSeek 密钥。", "The DeepSeek key is saved for this session."))
            elif os.getenv("DEEPSEEK_API_KEY"):
                st.info(tr(
                    "已检测到环境变量 DEEPSEEK_API_KEY（也可在下方填写临时会话密钥以覆盖）。",
                    "Detected DEEPSEEK_API_KEY in environment (you can override it for this session below).",
                ))
            with st.form("job_api_config", clear_on_submit=True):
                api_key = st.text_input(tr("DeepSeek API 密钥", "DeepSeek API key"), type="password", key="api_key_input")
                save_config = st.form_submit_button(tr("保存配置", "Save settings"))
            if save_config:
                if api_key.strip():
                    st.session_state.deepseek_api_key = api_key.strip()
                    st.session_state.pop("resume_job_results", None)
                    st.rerun()
                st.warning(tr("请填写 DeepSeek API 密钥。", "Enter your DeepSeek API key."))
            if st.button(tr("清除当前会话配置", "Clear session settings"), disabled=not st.session_state.get("deepseek_api_key")):
                st.session_state.pop("deepseek_api_key", None)
                st.session_state.pop("resume_job_results", None)
                st.rerun()
            m_col1, m_col2 = st.columns(2)
            with m_col1:
                search_model = st.selectbox(
                    tr("初筛与抓取模型", "Search & ranking model"),
                    ["deepseek-flash", "deepseek-chat"],
                    key="search_model_choice",
                )
            with m_col2:
                coach_model = st.selectbox(
                    tr("深度诊断与对比模型", "Coach & comparison model"),
                    ["deepseek-flash", "deepseek-chat", "deepseek-reasoner"],
                    key="coach_model_choice",
                )

        st.caption(tr(
            "点击搜索会将提取的简历文字交给 DeepSeek 模型，用于分析职业方向、生成查询词和匹配岗位。",
            "Searching sends the extracted résumé text to DeepSeek to suggest careers, generate queries, and match jobs.",
        ))
        city_choice = st.selectbox(
            tr("意向城市", "Preferred city"),
            list(city_names),
            format_func=lambda city: tr(city, city_names[city]),
            key="preferred_city",
            help=tr("常用城市可直接选择。也可以选择不限城市，或输入其他城市。", "Choose a common city, search anywhere, or enter another city."),
        )
        with st.form("resume_job_search"):
            if city_choice == "自定义城市":
                city = st.text_input(tr("自定义城市", "Other city"), key="custom_city", placeholder=tr("例如合肥", "e.g. Hefei"), max_chars=60).strip()
            else:
                city = "" if city_choice == "不限城市" else city_choice

            ncss_col1, ncss_col2 = st.columns(2)
            with ncss_col1:
                job_type_choice = st.selectbox(
                    tr("24365 招聘类型", "24365 Job type"),
                    [code for code, _ in JOB_TYPE_OPTIONS],
                    format_func=lambda code: tr(dict(JOB_TYPE_OPTIONS)[code], job_type_en[code]),
                    key="ncss_job_type",
                )
            with ncss_col2:
                degree_choice = st.selectbox(
                    tr("24365 学历要求", "24365 Degree filter"),
                    [code for code, _ in DEGREE_OPTIONS],
                    format_func=lambda code: tr(dict(DEGREE_OPTIONS)[code], degree_en[code]),
                    key="ncss_degree_code",
                )
            max_agent_steps = st.slider(
                tr("Agent 自主补救最大步数（1=仅首轮，2=自动调词，3=含全国扩围）", "Max Agent autonomous steps (1=single, 2=refine, 3=+nationwide)"),
                min_value=1,
                max_value=3,
                value=2,
                key="max_agent_steps",
            )
            regional_sites = st.checkbox(
                tr("补查本地公共招聘", "Also search local public job boards"),
                key="regional_sites",
                disabled=city_choice == "不限城市",
                help=tr("支持北京、上海、广东、浙江和江苏的部分城市。", "Selected cities in Beijing, Shanghai, Guangdong, Zhejiang and Jiangsu."),
            )
            if city_choice == "不限城市":
                st.caption(tr("选择意向城市后可补查本地公共招聘。", "Choose a city to search local public job boards."))
            guopin = st.checkbox(tr("补查国聘", "Also search Guopin"), key="guopin")
            company_sites = st.checkbox(
                tr("补查企业招聘站", "Also search employer career sites"),
                help=tr("使用同一 DeepSeek 密钥搜索和读取公开招聘页，会增加查询时间和 API 调用。", "Uses the same DeepSeek key to search public career sites. This adds time and API calls."),
                key="supplement_employers",
            )
            target_text = st.text_input(
                tr("优先查找的企业（选填）", "Target employers (optional)"),
                placeholder=tr("例如：字节跳动、腾讯", "e.g. ByteDance, Tencent"),
                max_chars=100,
                help=tr("填写后，本次补查会直接查这些企业的招聘站。留空时由 DeepSeek 选企业。", "Enter employers to search their career sites. Leave blank to let DeepSeek choose."),
                key="target_employers",
            )
            search_clicked = st.form_submit_button(tr("搜索在招岗位", "Search open jobs"), disabled=not resume_text)

        resume_id = sha256(resume_bytes).hexdigest()
        search_signature = (
            resume_id,
            city.strip(),
            job_type_choice,
            degree_choice,
            max_agent_steps,
            regional_sites and bool(city),
            guopin,
            company_sites or bool(target_text.strip()),
            target_text.strip(),
            search_model,
        )

        if search_clicked and city_choice == "自定义城市" and not city:
            st.warning(tr("请输入自定义城市，或选择不限城市。", "Enter a city or select Any city."))
        elif search_clicked:
            st.session_state.pop("resume_job_results", None)
            st.session_state.pop("job_comparison", None)
            st.session_state.pop("scoped_chat_history", None)
            previously_seen_keys = tracker.get_seen_keys()
            telemetry = RunTelemetry()
            started_at = time.perf_counter()
            stage_english = {
                "plan": "Analyzing résumé and generating career directions & queries...",
                "fetch": "Fetching enabled job sources in parallel...",
                "source_done": "Completed one job source retrieval.",
                "rank": "Deduplicating and scoring candidate jobs in batches...",
                "done": "Matching finished.",
            }
            try:
                with st.status(tr("正在查询岗位并匹配简历…", "Searching and matching jobs…"), expanded=True) as status:
                    def on_progress(stage_key, message):
                        status.write(tr(message, stage_english.get(stage_key, message)))

                    result = recommend_jobs(
                        resume_text,
                        city.strip(),
                        api_key=st.session_state.get("deepseek_api_key"),
                        include_company_sites=company_sites or bool(target_text.strip()),
                        target_companies=re.split(r"[、，,；;]+", target_text),
                        include_regional=regional_sites and bool(city),
                        include_guopin=guopin,
                        job_type=job_type_choice,
                        degree_code=degree_choice,
                        max_agent_steps=max_agent_steps,
                        model_name=search_model,
                        telemetry=telemetry,
                        progress_callback=on_progress,
                    )
                    elapsed = time.perf_counter() - started_at
                    status.update(
                        label=tr(f"检索与匹配完成（耗时 {elapsed:.1f} 秒）", f"Search & matching complete ({elapsed:.1f}s)"),
                        state="complete",
                        expanded=False,
                    )
            except RuntimeError as error:
                st.error(tr(str(error), f"Search failed. Details: {error}"))
            else:
                tracker.mark_seen([job for job, _status in result[4]])
                trace_snapshot = telemetry.snapshot()
                st.session_state.resume_job_results = (
                    resume_id,
                    city.strip(),
                    datetime.now(timezone.utc),
                    result,
                    search_signature,
                    previously_seen_keys,
                    trace_snapshot,
                )

        previous = st.session_state.get("resume_job_results")
        if previous and previous[0] == resume_id:
            _, searched_city, fetched_at, result, searched_signature, previously_seen_keys, trace_snapshot = previous
            careers, roles, failed, ranked, details, warning, company_visits = result
            trace_steps, usage_stats = trace_snapshot

            if searched_signature != search_signature:
                st.info(tr(
                    "当前搜索选项已调整，下方展示的是上一次查询结果；点击「搜索在招岗位」可按新条件刷新。",
                    "Search options changed since this result was generated. Click Search open jobs to refresh.",
                ))
            if language == "English":
                st.caption("Résumé quotations, job postings, and model-generated content retain their original language.")

            with st.expander(tr("Agent 执行轨迹与调用统计", "Agent Execution Trace & Telemetry")):
                models_text = ", ".join(usage_stats.models_used) or search_model
                token_info = f" · Tokens: {usage_stats.total_tokens}" if usage_stats.total_tokens else ""
                st.caption(tr(
                    f"LLM 调用：{usage_stats.llm_calls} 次 · 总耗时：{usage_stats.total_duration_s:.1f} 秒 · 模型：{models_text}{token_info}",
                    f"LLM calls: {usage_stats.llm_calls} · Duration: {usage_stats.total_duration_s:.1f}s · Models: {models_text}{token_info}",
                ))
                for step in trace_steps:
                    st.write(f"**#{step.step_number} [{step.phase}]** {step.decision}")
                    st.caption(f"{step.tool} ({step.params_summary}) → {step.result_summary} · {step.duration_ms}ms")

            st.subheader(tr("与简历相关的职业", "Career directions"))
            if not careers:
                st.info(tr("本次没有提取到职业方向或搜索线索。", "No career directions or search terms were identified."))
            for career in careers:
                st.text(career.title)
                st.write(career.reason)
                if career.resume_evidence:
                    st.caption(tr(f"简历依据：{career.resume_evidence}", f"Résumé evidence: {career.resume_evidence}"))
                else:
                    st.caption(tr("探索方向 · 暂无可展示的简历原文引文", "Exploratory direction · No résumé quotation available"))

            st.subheader(tr("在招岗位", "Open jobs"))
            shown_city = tr(searched_city or "不限", city_names.get(searched_city, searched_city or "Any city"))
            search_terms = " · ".join(roles)
            st.caption(tr(f"本次 24365 查询词：{search_terms} · 地点：{shown_city}", f"24365 queries: {search_terms} · Location: {shown_city}"))
            counts = Counter(job.source for job, _ in details)
            source_summary = " · ".join(
                f"{tr(source, source_names.get(source, source))} ({count})"
                for source, count in counts.items()
            )
            st.caption(tr("岗位来源", "Sources") + " · " + (source_summary or tr("暂无岗位", "No jobs")))

            if company_visits:
                with st.expander(tr("查看本次补查的企业", "Employers checked in this search")):
                    for company, entries in company_visits:
                        st.text(company)
                        if not entries:
                            st.caption(tr("未确认招聘入口", "Career site not confirmed"))
                        for index, entry in enumerate(entries, start=1):
                            st.link_button(tr(f"查看 {company} 招聘入口 {index}", f"{company} career site {index}"), entry)
            jd_count = sum(bool(job.description) for job, _ in details)
            st.caption(tr(
                f"查询时间：{fetched_at:%Y-%m-%d %H:%M} UTC · 获取 {len(details)} 个岗位，其中 {jd_count} 个有可用 JD。",
                f"Searched at {fetched_at:%Y-%m-%d %H:%M} UTC · {len(details)} jobs, {jd_count} with descriptions.",
            ))
            if failed:
                st.warning(tr(f"有 {failed} 组 24365 查询未完成，本次覆盖范围有限。", f"{failed} queries to 24365 could not be completed."))
            if warning:
                for notice in warning.splitlines():
                    st.warning(tr(notice, f"Search notice: {notice}"))
            if not ranked and not warning:
                st.info(tr("本次没有找到可推荐的岗位。可展开候选岗位查看详情。", "No jobs were recommended in this search. Expand the candidate list for details."))

            filtered_ranked = ranked
            if ranked:
                available_sources = list(dict.fromkeys(job.source for job, _ in ranked))
                filter_col1, filter_col2 = st.columns([2, 1])
                with filter_col1:
                    selected_sources = st.multiselect(
                        tr("按来源筛选", "Filter by source"),
                        available_sources,
                        default=available_sources,
                        format_func=lambda src: tr(src, source_names.get(src, src)),
                        key="filter_sources",
                    )
                with filter_col2:
                    min_score = st.slider(
                        tr("最低匹配分", "Minimum score"),
                        min_value=0,
                        max_value=100,
                        value=0,
                        step=5,
                        key="filter_min_score",
                    )
                chk_col1, chk_col2 = st.columns(2)
                with chk_col1:
                    only_with_jd = st.checkbox(
                        tr("仅显示含完整 JD 的岗位", "Only jobs with full description"),
                        key="filter_only_jd",
                    )
                with chk_col2:
                    hide_seen = st.checkbox(
                        tr("隐藏历史已看过岗位", "Hide previously seen jobs"),
                        key="filter_hide_seen",
                    )
                filtered_ranked = [
                    (job, match)
                    for job, match in ranked
                    if job.source in selected_sources
                    and match.score >= min_score
                    and (not only_with_jd or bool(job.description))
                    and (not hide_seen or make_job_key(job) not in previously_seen_keys)
                ]
                export_col1, export_col2 = st.columns(2)
                with export_col1:
                    st.download_button(
                        tr("导出 Markdown 报告", "Export Markdown report"),
                        data=export_results_markdown(careers, roles, searched_city, fetched_at, filtered_ranked, language=language),
                        file_name="resume_job_recommendations.md",
                        mime="text/markdown",
                    )
                with export_col2:
                    st.download_button(
                        tr("导出 CSV 表格", "Export CSV table"),
                        data=export_results_csv(filtered_ranked, language=language),
                        file_name="resume_job_recommendations.csv",
                        mime="text/csv",
                    )
                if not filtered_ranked:
                    st.info(tr("当前筛选条件下没有匹配的岗位，可放宽筛选条件。", "No jobs match the current filters. Try relaxing them."))

            saved_keys = tracker.get_saved_keys()
            diagnoses_store = st.session_state.setdefault("job_diagnoses", {})
            for job, match in filtered_ranked:
                job_key = make_job_key(job)
                diag_key = (resume_id, job.url, job.title, job.company)
                key_hash = sha256("|".join(diag_key).encode("utf-8")).hexdigest()[:12]
                cached_diagnosis = diagnoses_store.get(diag_key)
                is_seen_before = job_key in previously_seen_keys
                is_saved = job_key in saved_keys

                with st.container(border=True):
                    header_col, score_col = st.columns([4, 1])
                    with header_col:
                        st.markdown(f"**{job.title}** · {job.company} · {job.location or tr('地点未注明', 'Location not listed')}")
                    with score_col:
                        st.markdown(f"**{tr('匹配度', 'Match')} {match.score}/100**")
                    st.progress(max(0, min(100, match.score)) / 100)

                    meta_parts = []
                    if getattr(job, "salary", ""):
                        meta_parts.append(tr(f"薪资：{job.salary}", f"Salary: {job.salary}"))
                    if getattr(job, "degree", ""):
                        meta_parts.append(tr(f"学历：{job.degree}", f"Degree: {job.degree}"))
                    if getattr(job, "published_at", ""):
                        meta_parts.append(tr(f"发布：{job.published_at}", f"Published: {job.published_at}"))
                    if is_seen_before:
                        meta_parts.append(tr("历史已浏览", "Seen before"))
                    if meta_parts:
                        st.caption(" · ".join(meta_parts))

                    if not job.description:
                        st.caption(tr("初步推荐 · 依据职位名称，完整 JD 待确认", "Preliminary match · Based on the title, full description unconfirmed"))
                    st.write(match.reason)
                    if match.pending:
                        st.caption(tr(f"待确认：{match.pending}", f"To verify: {match.pending}"))
                    st.caption(tr(f"简历依据：{match.resume_evidence}", f"Résumé evidence: {match.resume_evidence}"))
                    st.caption(tr(f"来源：{job.source}", f"Source: {source_names.get(job.source, job.source)}"))

                    action_col1, action_col2, action_col3 = st.columns(3)
                    with action_col1:
                        st.link_button(tr("查看职位原文", "View posting"), job.url)
                    with action_col2:
                        coach_label = (
                            tr("重新生成深度诊断", "Refresh diagnosis")
                            if cached_diagnosis is not None
                            else tr("深度诊断与简历定制", "Deep diagnosis")
                        )
                        if st.button(coach_label, key=f"coach_btn_{key_hash}"):
                            try:
                                with st.spinner(tr("正在生成单岗深度诊断、改写建议与面试题…", "Generating deep diagnosis, rewrites & interview prep…")):
                                    cached_diagnosis = diagnose_job(
                                        resume_text,
                                        job,
                                        match,
                                        api_key=st.session_state.get("deepseek_api_key"),
                                        model_name=coach_model,
                                    )
                            except RuntimeError as error:
                                st.error(tr(str(error), f"Diagnosis failed. Details: {error}"))
                            else:
                                diagnoses_store[diag_key] = cached_diagnosis
                                if is_saved:
                                    tracker.update_job(
                                        job_key,
                                        diagnosis_md=export_diagnosis_markdown(job, match, cached_diagnosis, language=language),
                                    )
                    with action_col3:
                        save_label = tr("已收藏 ✓", "Saved ✓") if is_saved else tr("收藏到看板", "Save to tracker")
                        if st.button(save_label, key=f"save_btn_{key_hash}", disabled=is_saved):
                            diag_md = (
                                export_diagnosis_markdown(job, match, cached_diagnosis, language=language)
                                if cached_diagnosis is not None
                                else ""
                            )
                            tracker.save_job(job, match, diagnosis_md=diag_md)
                            st.rerun()

                    if cached_diagnosis is not None:
                        diag = cached_diagnosis.diagnosis
                        with st.expander(tr("深度诊断与简历定制报告", "Deep Diagnosis & Tailoring Report"), expanded=True):
                            for diag_warning in cached_diagnosis.warnings:
                                st.warning(tr(diag_warning, f"Verification notice: {diag_warning}"))
                            if diag.summary:
                                st.info(diag.summary)
                            tab_fit, tab_rewrite, tab_interview, tab_outreach = st.tabs([
                                tr("优势与差距", "Strengths & Gaps"),
                                tr("简历改写建议", "Résumé Rewrites"),
                                tr("定向面试题", "Interview Prep"),
                                tr("HR 开场白与导出", "Outreach & Export"),
                            ])
                            with tab_fit:
                                st.markdown(f"**{tr('已命中优势（已核验原文）', 'Verified Strengths')}**")
                                if not diag.strengths:
                                    st.caption(tr("暂无通过原文核验的优势条目。", "No verified strengths found."))
                                for item in diag.strengths:
                                    st.write(f"- **{item.requirement}**：{item.explanation}")
                                    st.caption(tr(f"简历依据：{item.resume_evidence}", f"Résumé evidence: {item.resume_evidence}"))
                                st.markdown(f"**{tr('差距与补救建议', 'Skill Gaps & Advice')}**")
                                if not diag.gaps:
                                    st.caption(tr("暂未发现明显硬性差距。", "No major gaps identified."))
                                severity_labels = {
                                    "high": tr("高优先级", "High"),
                                    "medium": tr("中优先级", "Medium"),
                                    "low": tr("低优先级", "Low"),
                                }
                                for item in diag.gaps:
                                    sev = severity_labels.get(item.severity, item.severity)
                                    st.write(f"- **[{sev}] {item.requirement}**：{item.action_advice}")
                            with tab_rewrite:
                                st.caption(tr(
                                    "仅基于你的真实简历原句做表达重构，勾选后可一键导出定制版简历（未勾选段落原样保留）。",
                                    "Rewrites are strictly grounded in your résumé. Select items to export a tailored résumé.",
                                ))
                                if not diag.rewrites:
                                    st.info(tr("暂无通过原文核验的改写建议。", "No verified rewrite suggestions available."))
                                else:
                                    accepted_rewrites = []
                                    for idx, item in enumerate(diag.rewrites, start=1):
                                        st.markdown(f"**{idx}. {tr('简历原句', 'Original')}**")
                                        st.text(item.original_excerpt)
                                        st.markdown(f"**{tr('建议改写', 'Suggested rewrite')}**")
                                        st.success(item.suggested_rewrite)
                                        st.caption(tr(f"调整原因：{item.rationale}", f"Rationale: {item.rationale}"))
                                        if st.checkbox(
                                            tr(f"采纳第 {idx} 条改写", f"Accept rewrite #{idx}"),
                                            value=True,
                                            key=f"accept_rw_{key_hash}_{idx}",
                                        ):
                                            accepted_rewrites.append(item)
                                    tailored_text, applied_cnt, _ = apply_verified_rewrites(resume_text, accepted_rewrites)
                                    tl_col1, tl_col2 = st.columns(2)
                                    with tl_col1:
                                        st.download_button(
                                            tr("下载定制版简历 (.docx)", "Download tailored résumé (.docx)"),
                                            data=build_tailored_resume_docx(tailored_text, job, language=language),
                                            file_name=f"tailored_resume_{key_hash}.docx",
                                            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                            disabled=applied_cnt == 0,
                                            key=f"dl_tailor_docx_{key_hash}",
                                        )
                                    with tl_col2:
                                        st.download_button(
                                            tr("下载定制版简历 (.md)", "Download tailored résumé (.md)"),
                                            data=build_tailored_resume_markdown(tailored_text, job, applied_cnt, language=language),
                                            file_name=f"tailored_resume_{key_hash}.md",
                                            mime="text/markdown",
                                            disabled=applied_cnt == 0,
                                            key=f"dl_tailor_md_{key_hash}",
                                        )
                            with tab_interview:
                                if not diag.interview_questions:
                                    st.caption(tr("暂无定向面试题。", "No interview questions generated."))
                                for idx, item in enumerate(diag.interview_questions, start=1):
                                    st.write(f"**{idx}. {item.question}** · `{item.focus_area}`")
                                    st.write(tr(f"作答切入点：{item.answer_angle}", f"Answer angle: {item.answer_angle}"))
                                    if item.resume_evidence:
                                        st.caption(tr(f"关联简历经历：{item.resume_evidence}", f"Résumé reference: {item.resume_evidence}"))
                            with tab_outreach:
                                if diag.outreach_message_zh:
                                    st.markdown(f"**{tr('中文 HR 开场白', 'Chinese HR Outreach')}**")
                                    st.code(diag.outreach_message_zh, language=None)
                                if diag.outreach_message_en:
                                    st.markdown(f"**{tr('英文 HR 开场白', 'English HR Outreach')}**")
                                    st.code(diag.outreach_message_en, language=None)
                                st.download_button(
                                    tr("导出单岗诊断报告 (.md)", "Export diagnosis report (.md)"),
                                    data=export_diagnosis_markdown(job, match, cached_diagnosis, language=language),
                                    file_name=f"diagnosis_{key_hash}.md",
                                    mime="text/markdown",
                                    key=f"dl_diag_{key_hash}",
                                )

                    with st.expander(tr("职位描述", "Job description")):
                        st.text(job.description or tr("平台未提供可用的职位描述。", "No usable job description was provided."))

            if len(filtered_ranked) >= 2:
                with st.expander(tr("多岗位横向对比（选 2–4 个）", "Side-by-Side Job Comparison (2–4 jobs)")):
                    option_indices = list(range(len(filtered_ranked)))
                    chosen_indices = st.multiselect(
                        tr("选择要对比的岗位", "Select jobs to compare"),
                        option_indices,
                        default=option_indices[: min(3, len(option_indices))],
                        format_func=lambda idx: f"{filtered_ranked[idx][0].title} · {filtered_ranked[idx][0].company} ({filtered_ranked[idx][1].score})",
                        max_selections=4,
                        key="compare_select",
                    )
                    if st.button(tr("生成横向对比矩阵", "Compare selected jobs"), key="run_compare_btn", disabled=len(chosen_indices) < 2):
                        selected_pairs = [filtered_ranked[idx] for idx in chosen_indices]
                        try:
                            with st.spinner(tr("正在生成多岗位横向对比…", "Generating side-by-side comparison…")):
                                comp_result = compare_jobs(
                                    resume_text,
                                    selected_pairs,
                                    api_key=st.session_state.get("deepseek_api_key"),
                                    model_name=coach_model,
                                )
                        except (RuntimeError, ValueError) as error:
                            st.error(tr(str(error), f"Comparison failed: {error}"))
                        else:
                            st.session_state.job_comparison = comp_result

                    comp_result = st.session_state.get("job_comparison")
                    if comp_result is not None:
                        comp = comp_result.comparison
                        st.info(comp.overall_recommendation)
                        if comp.priority_order:
                            st.write(tr("推荐投递优先级：", "Recommended priority: ") + " → ".join(comp.priority_order))
                        if comp.rows:
                            st.table([
                                {
                                    tr("岗位", "Job"): row.job_label,
                                    tr("技术契合", "Tech Fit"): row.tech_fit,
                                    tr("短板成本", "Gap Effort"): row.gap_effort,
                                    tr("成长信号", "Growth Signal"): row.growth_signal,
                                    tr("建议策略", "Action"): row.recommended_action,
                                }
                                for row in comp.rows
                            ])
                        for tradeoff in comp.key_tradeoffs:
                            st.caption(f"• {tradeoff}")

            if ranked:
                with st.expander(tr("基于当前结果的对话式追问", "Scoped Q&A on Current Results")):
                    chat_history = st.session_state.setdefault("scoped_chat_history", [])
                    for role, content in chat_history:
                        st.markdown(f"**{tr('你', 'You') if role == 'user' else 'Agent'}**: {content}")
                    with st.form("scoped_chat_form", clear_on_submit=True):
                        user_q = st.text_input(
                            tr("输入追问（仅依据当前简历与已检索岗位回答）", "Ask a follow-up (scoped to your résumé & current jobs)"),
                            placeholder=tr("例如：前三个岗位哪个最适合应届生？两周内我该先补什么？", "e.g. Which of the top 3 fits a new grad best?"),
                            key="scoped_q_input",
                        )
                        q_submitted = st.form_submit_button(tr("发送追问", "Ask"))
                    if q_submitted and user_q.strip():
                        try:
                            with st.spinner(tr("正在思考…", "Thinking…")):
                                answer = answer_job_question(
                                    resume_text,
                                    ranked,
                                    user_q.strip(),
                                    chat_history,
                                    api_key=st.session_state.get("deepseek_api_key"),
                                    model_name=coach_model,
                                )
                        except (RuntimeError, ValueError) as error:
                            st.error(tr(str(error), f"Q&A failed: {error}"))
                        else:
                            chat_history.append(("user", user_q.strip()))
                            chat_history.append(("assistant", answer))
                            st.rerun()
                    if chat_history and st.button(tr("清空追问记录", "Clear Q&A history"), key="clear_scoped_chat"):
                        st.session_state.pop("scoped_chat_history", None)
                        st.rerun()

            if details:
                with st.expander(tr("查看本次候选岗位", "View candidate jobs")):
                    for job, status in details:
                        st.write(f"{job.title} · {job.company} · {job.location or tr('地点未注明', 'Location not listed')}")
                        status_names = {
                            "已推荐": "Recommended",
                            "初步推荐（仅职位名称）": "Preliminary recommendation (title only)",
                            "简历证据未通过原文校验": "Résumé evidence could not be verified",
                            "模型未给出匹配项": "No match identified by the model",
                            "本次未完成模型评估": "Model assessment incomplete",
                        }
                        st.caption(tr(status, status_names.get(status, status)))
                        st.caption(tr(f"来源：{job.source}", f"Source: {source_names.get(job.source, job.source)}"))
                        st.link_button(tr(f"打开职位原文 · {job.title}", f"Open posting · {job.title}"), job.url)

with tab_tracker:
    st.subheader(tr("本地投递追踪看板", "Local Application Tracker"))
    st.caption(tr(
        "收藏数据保存在本地 SQLite 数据库（resume_job_tracker.db），刷新页面或重启后仍保留。",
        "Saved jobs persist locally in resume_job_tracker.db across refreshes and restarts.",
    ))
    all_saved = tracker.list_saved_jobs()
    status_counts = Counter(item.status for item in all_saved)
    stat_cols = st.columns(len(TRACKER_STATUSES))
    for col, status_name in zip(stat_cols, TRACKER_STATUSES):
        with col:
            st.metric(tr(status_name, tracker_status_en[status_name]), status_counts.get(status_name, 0))

    filter_choices = ["全部", *TRACKER_STATUSES]
    selected_tracker_status = st.selectbox(
        tr("按投递状态筛选", "Filter by application status"),
        filter_choices,
        format_func=lambda s: tr("全部", "All") if s == "全部" else tr(s, tracker_status_en[s]),
        key="tracker_status_filter",
    )
    visible_saved = (
        all_saved
        if selected_tracker_status == "全部"
        else [item for item in all_saved if item.status == selected_tracker_status]
    )
    if not visible_saved:
        st.info(tr("当前看板暂无收藏岗位，可在检索结果中点击「收藏到看板」。", "No saved jobs yet. Click Save to tracker on any search result."))
    for item in visible_saved:
        with st.container(border=True):
            t_col1, t_col2 = st.columns([4, 1])
            with t_col1:
                st.markdown(f"**{item.title}** · {item.company} · {item.location or tr('地点未注明', 'Location not listed')}")
            with t_col2:
                if item.score is not None:
                    st.markdown(f"**{tr('匹配度', 'Match')} {item.score}/100**")
            meta = [tr(f"来源：{item.source}", f"Source: {source_names.get(item.source, item.source)}")]
            if item.salary:
                meta.append(item.salary)
            if item.degree:
                meta.append(item.degree)
            meta.append(tr(f"更新：{item.updated_at} UTC", f"Updated: {item.updated_at} UTC"))
            st.caption(" · ".join(meta))
            if item.reason:
                st.write(item.reason)
            new_status = st.selectbox(
                tr("投递状态", "Status"),
                list(TRACKER_STATUSES),
                index=list(TRACKER_STATUSES).index(item.status) if item.status in TRACKER_STATUSES else 0,
                format_func=lambda s: tr(s, tracker_status_en[s]),
                key=f"tr_status_{item.job_key}",
            )
            new_notes = st.text_area(
                tr("个人备注", "Notes"),
                value=item.notes,
                height=70,
                key=f"tr_notes_{item.job_key}",
            )
            b_col1, b_col2, b_col3 = st.columns(3)
            with b_col1:
                if st.button(tr("保存状态与备注", "Save update"), key=f"tr_save_{item.job_key}"):
                    tracker.update_job(item.job_key, status=new_status, notes=new_notes)
                    st.success(tr("已保存更新。", "Saved."))
                    st.rerun()
            with b_col2:
                st.link_button(tr("查看职位原文", "View posting"), item.url)
            with b_col3:
                if st.button(tr("移出看板", "Remove"), key=f"tr_del_{item.job_key}"):
                    tracker.delete_job(item.job_key)
                    st.rerun()
            if item.diagnosis_md:
                with st.expander(tr("已保存的深度诊断报告", "Saved diagnosis report")):
                    st.markdown(item.diagnosis_md)
