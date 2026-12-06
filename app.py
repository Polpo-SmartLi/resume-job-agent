import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256

from dotenv import load_dotenv
import streamlit as st
from pypdf.errors import PdfReadError

from export_utils import export_diagnosis_markdown, export_results_csv, export_results_markdown
from job_coach import diagnose_job
from job_recommendation import recommend_jobs
from resume_parser import extract_resume_from_file

load_dotenv(override=False)

language = st.radio("语言 / Language", ["中文", "English"], horizontal=True, key="ui_language")


source_names = {
    "24365": "24365", "国聘": "Guopin", "北京公共就业": "Beijing Public Employment",
    "乐业上海": "Shanghai Public Employment", "广东公共招聘": "Guangdong Public Recruitment",
    "浙江人才网": "Zhejiang Talent Network", "江苏公共就业": "Jiangsu Public Employment",
    "企业招聘页待核实": "Employer career site (unverified)",
}


def tr(chinese, english):
    return english if language == "English" else chinese


city_names = {
    "不限城市": "Any city", "北京": "Beijing", "上海": "Shanghai",
    "深圳": "Shenzhen", "杭州": "Hangzhou", "广州": "Guangzhou",
    "成都": "Chengdu", "南京": "Nanjing", "武汉": "Wuhan",
    "苏州": "Suzhou", "西安": "Xi’an", "自定义城市": "Other city",
}

st.title(tr("求职投递助手", "Job Search Assistant"))
resume = st.file_uploader(
    tr("上传原始简历（支持 PDF / DOCX / TXT / MD）", "Upload your résumé (PDF / DOCX / TXT / MD)"),
    type=["pdf", "docx", "txt", "md"],
    key="resume_upload",
)

if resume is None:
    st.info(tr("请先上传一份简历文件（支持 PDF、DOCX、TXT 或 Markdown）。", "Upload a résumé file (PDF, DOCX, TXT, or Markdown) to get started."))
    st.stop()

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
with st.expander(tr("API 配置", "API settings")):
    st.caption(tr("密钥仅用于当前网页会话，关闭会话后需要重新填写；也可通过项目根目录 .env 配置 DEEPSEEK_API_KEY。", "Your key is saved for this session, or you can configure DEEPSEEK_API_KEY in .env."))
    if st.session_state.get("deepseek_api_key"):
        st.success(tr("已保存当前会话的 DeepSeek 密钥。", "The DeepSeek key is saved for this session."))
    elif os.getenv("DEEPSEEK_API_KEY"):
        st.info(tr("已检测到环境变量 DEEPSEEK_API_KEY（也可在下方填写临时会话密钥以覆盖）。", "Detected DEEPSEEK_API_KEY in environment (you can override it for this session below)."))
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
st.caption(tr("点击搜索会将提取的简历文字交给 DeepSeek 模型，用于分析职业方向、生成查询词和匹配岗位。", "Searching sends the extracted résumé text to DeepSeek to suggest careers, generate queries, and match jobs."))
city_choice = st.selectbox(
    tr("意向城市", "Preferred city"),
    list(city_names),
    format_func=lambda city: tr(city, city_names[city]),
    key="preferred_city",
    help=tr("常用城市可直接选择。也可以选择不限城市，或输入其他城市。", "Choose a common city, search anywhere, or enter another city.")
)
with st.form("resume_job_search"):
    if city_choice == "自定义城市":
        city = st.text_input(tr("自定义城市", "Other city"), key="custom_city", placeholder=tr("例如合肥", "e.g. Hefei"), max_chars=60).strip()
    else:
        city = "" if city_choice == "不限城市" else city_choice
    regional_sites = st.checkbox(tr("补查本地公共招聘", "Also search local public job boards"), key="regional_sites", disabled=city_choice == "不限城市", help=tr("支持北京、上海、广东、浙江和江苏的部分城市。", "Selected cities in Beijing, Shanghai, Guangdong, Zhejiang and Jiangsu."))
    if city_choice == "不限城市":
        st.caption(tr("选择意向城市后可补查本地公共招聘。", "Choose a city to search local public job boards."))
    guopin = st.checkbox(tr("补查国聘", "Also search Guopin"), key="guopin")
    company_sites = st.checkbox(tr("补查企业招聘站", "Also search employer career sites"), help=tr("使用同一 DeepSeek 密钥搜索和读取公开招聘页，会增加查询时间和 API 调用。", "Uses the same DeepSeek key to search public career sites. This adds time and API calls."), key="supplement_employers")
    target_text = st.text_input(tr("优先查找的企业（选填）", "Target employers (optional)"), placeholder=tr("例如：字节跳动、腾讯", "e.g. ByteDance, Tencent"), max_chars=100, help=tr("填写后，本次补查会直接查这些企业的招聘站。留空时由 DeepSeek 选企业。", "Enter employers to search their career sites. Leave blank to let DeepSeek choose."), key="target_employers")
    search_clicked = st.form_submit_button(tr("搜索在招岗位", "Search open jobs"), disabled=not resume_text)

resume_id = sha256(resume_bytes).hexdigest()
search_signature = (
    resume_id,
    city.strip(),
    regional_sites and bool(city),
    guopin,
    company_sites or bool(target_text.strip()),
    target_text.strip(),
)

if search_clicked and city_choice == "自定义城市" and not city:
    st.warning(tr("请输入自定义城市，或选择不限城市。", "Enter a city or select Any city."))
elif search_clicked:
    st.session_state.pop("resume_job_results", None)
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
        st.session_state.resume_job_results = (resume_id, city.strip(), datetime.now(timezone.utc), result, search_signature)

previous = st.session_state.get("resume_job_results")
if previous and previous[0] == resume_id:
    _, searched_city, fetched_at, result, searched_signature = previous
    careers, roles, failed, ranked, details, warning, company_visits = result
    if searched_signature != search_signature:
        st.info(tr(
            "当前搜索选项已调整，下方展示的是上一次查询结果；点击「搜索在招岗位」可按新条件刷新。",
            "Search options changed since this result was generated. Click Search open jobs to refresh.",
        ))
    if language == "English":
        st.caption("Résumé quotations, job postings, and model-generated content retain their original language.")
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
    st.caption(tr(f"查询时间：{fetched_at:%Y-%m-%d %H:%M} UTC · 获取 {len(details)} 个岗位，其中 {jd_count} 个有可用 JD。", f"Searched at {fetched_at:%Y-%m-%d %H:%M} UTC · {len(details)} jobs, {jd_count} with descriptions."))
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
        only_with_jd = st.checkbox(
            tr("仅显示含完整 JD 的岗位", "Only jobs with full description"),
            key="filter_only_jd",
        )
        filtered_ranked = [
            (job, match)
            for job, match in ranked
            if job.source in selected_sources
            and match.score >= min_score
            and (not only_with_jd or bool(job.description))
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

    diagnoses_store = st.session_state.setdefault("job_diagnoses", {})
    for job, match in filtered_ranked:
        diag_key = (resume_id, job.url, job.title, job.company)
        key_hash = sha256("|".join(diag_key).encode("utf-8")).hexdigest()[:12]
        cached_diagnosis = diagnoses_store.get(diag_key)
        with st.container(border=True):
            header_col, score_col = st.columns([4, 1])
            with header_col:
                st.markdown(f"**{job.title}** · {job.company} · {job.location or tr('地点未注明', 'Location not listed')}")
            with score_col:
                st.markdown(f"**{tr('匹配度', 'Match')} {match.score}/100**")
            st.progress(max(0, min(100, match.score)) / 100)
            if not job.description:
                st.caption(tr("初步推荐 · 依据职位名称，完整 JD 待确认", "Preliminary match · Based on the title, full description unconfirmed"))
            st.write(match.reason)
            if match.pending:
                st.caption(tr(f"待确认：{match.pending}", f"To verify: {match.pending}"))
            st.caption(tr(f"简历依据：{match.resume_evidence}", f"Résumé evidence: {match.resume_evidence}"))
            st.caption(tr(f"来源：{job.source}", f"Source: {source_names.get(job.source, job.source)}"))
            action_col1, action_col2 = st.columns(2)
            with action_col1:
                st.link_button(tr(f"查看职位原文 · {job.title}", f"View posting · {job.title}"), job.url)
            with action_col2:
                coach_label = (
                    tr("重新生成深度诊断", "Refresh deep diagnosis")
                    if cached_diagnosis is not None
                    else tr("深度诊断与简历定制", "Deep diagnosis & tailoring")
                )
                if st.button(coach_label, key=f"coach_btn_{key_hash}"):
                    try:
                        with st.spinner(tr("正在生成单岗深度诊断、改写建议与面试题…", "Generating deep diagnosis, rewrites & interview prep…")):
                            cached_diagnosis = diagnose_job(
                                resume_text,
                                job,
                                match,
                                api_key=st.session_state.get("deepseek_api_key"),
                            )
                    except RuntimeError as error:
                        st.error(tr(str(error), f"Diagnosis failed. Details: {error}"))
                    else:
                        diagnoses_store[diag_key] = cached_diagnosis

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
                            "仅基于你的真实简历原句做表达重构，严禁编造经历或量化数字。",
                            "Rewrites are strictly grounded in your original résumé text without fabricated claims.",
                        ))
                        if not diag.rewrites:
                            st.info(tr("暂无通过原文核验的改写建议。", "No verified rewrite suggestions available."))
                        for idx, item in enumerate(diag.rewrites, start=1):
                            st.markdown(f"**{idx}. {tr('简历原句', 'Original')}**")
                            st.text(item.original_excerpt)
                            st.markdown(f"**{tr('建议改写', 'Suggested rewrite')}**")
                            st.success(item.suggested_rewrite)
                            st.caption(tr(f"调整原因：{item.rationale}", f"Rationale: {item.rationale}"))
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
