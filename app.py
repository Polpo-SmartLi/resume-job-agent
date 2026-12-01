import re
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256

import streamlit as st
from pypdf.errors import PdfReadError

from job_recommendation import recommend_jobs
from resume_parser import extract_resume_text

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
resume = st.file_uploader(tr("上传原始简历", "Upload your résumé"), type=["pdf"], key="resume_upload")

if resume is None:
    st.info(tr("请先上传一份 PDF 简历。", "Upload a PDF résumé to get started."))
    st.stop()

st.success(tr(f"已选择简历：{resume.name}", f"Selected résumé: {resume.name}"))

resume_bytes = resume.getvalue()
resume_text = ""

try:
    resume_text = extract_resume_text(resume_bytes)
except (PdfReadError, OSError, ValueError):
    st.warning(tr("无法读取这份 PDF 的文字。请换一份可以复制文字的 PDF。", "The PDF text could not be read. Upload a PDF with selectable text."))
else:
    if resume_text:
        st.success(tr(f"已读取简历文字，共 {len(resume_text)} 个字符。", f"Extracted {len(resume_text)} characters from the résumé."))
    else:
        st.info(tr("没有提取到文字，可能是扫描版 PDF。请上传带文本层的 PDF。", "No text was found. If this is a scan, upload a PDF with a text layer."))

st.subheader(tr("根据简历找岗位", "Find jobs from your résumé"))
with st.expander(tr("API 配置", "API settings")):
    st.caption(tr("密钥仅用于当前网页会话，关闭会话后需要重新填写。", "Your key is saved for this session. Enter it again after closing the session."))
    if st.session_state.get("deepseek_api_key"):
        st.success(tr("已保存当前会话的 DeepSeek 密钥。", "The DeepSeek key is saved for this session."))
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
if search_clicked and city_choice == "自定义城市" and not city:
    st.warning(tr("请输入自定义城市，或选择不限城市。", "Enter a city or select Any city."))
elif search_clicked:
    st.session_state.pop("resume_job_results", None)
    try:
        with st.spinner(tr("正在查询岗位并匹配简历…", "Searching and matching jobs…")):
            result = recommend_jobs(
                resume_text, city.strip(), api_key=st.session_state.get("deepseek_api_key"),
                include_company_sites=company_sites or bool(target_text.strip()),
                target_companies=re.split(r"[、，,；;]+", target_text),
                include_regional=regional_sites and bool(city), include_guopin=guopin,
            )
    except RuntimeError as error:
        st.error(tr(str(error), f"Search failed. Details: {error}"))
    else:
        st.session_state.resume_job_results = (resume_id, city.strip(), datetime.now(timezone.utc), result)

previous = st.session_state.get("resume_job_results")
if previous and previous[0] == resume_id:
    _, searched_city, fetched_at, result = previous
    careers, roles, failed, ranked, details, warning, company_visits = result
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
    for job, match in ranked:
        st.write(f"{job.title} · {job.company} · {job.location or tr('地点未注明', 'Location not listed')}")
        if not job.description:
            st.caption(tr("初步推荐 · 依据职位名称，完整 JD 待确认", "Preliminary match · Based on the title, full description unconfirmed"))
        st.write(match.reason)
        if match.pending:
            st.caption(tr(f"待确认：{match.pending}", f"To verify: {match.pending}"))
        st.caption(tr(f"简历依据：{match.resume_evidence}", f"Résumé evidence: {match.resume_evidence}"))
        st.caption(tr(f"来源：{job.source}", f"Source: {source_names.get(job.source, job.source)}"))
        st.link_button(tr(f"查看职位原文 · {job.title}", f"View posting · {job.title}"), job.url)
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
