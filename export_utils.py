"""Export utilities for job recommendations in Markdown and CSV formats."""

import csv
import io


def export_results_markdown(careers, roles, city, fetched_at, ranked, language="中文"):
    """Build a structured Markdown report of career directions and matched jobs."""
    is_english = language == "English"
    lines = [
        "# Job Search Recommendations" if is_english else "# 求职岗位推荐报告",
        "",
        f"- **{'Searched at' if is_english else '查询时间'}**: {fetched_at:%Y-%m-%d %H:%M} UTC",
        f"- **{'Preferred city' if is_english else '意向城市'}**: {city or ('Any city' if is_english else '不限')}",
        f"- **{'Search queries' if is_english else '查询关键词'}**: {' · '.join(roles) if roles else '-'}",
        "",
        f"## {'Career Directions' if is_english else '推荐职业方向'}",
        "",
    ]
    if not careers:
        lines.append("- None" if is_english else "- 暂无")
    for career in careers:
        lines.append(f"### {career.title}")
        lines.append(career.reason)
        if career.resume_evidence:
            label = "Résumé evidence" if is_english else "简历依据"
            lines.append(f"- **{label}**: {career.resume_evidence}")
        lines.append("")

    lines.append(f"## {'Recommended Jobs' if is_english else '匹配岗位列表'} ({len(ranked)})")
    lines.append("")
    if not ranked:
        lines.append("No matching jobs in current filter." if is_english else "当前筛选条件下暂无匹配岗位。")
    for index, (job, match) in enumerate(ranked, start=1):
        location = job.location or ("Location not listed" if is_english else "地点未注明")
        lines.append(f"### {index}. {job.title} — {job.company} ({match.score}/100)")
        lines.append(f"- **{'Location' if is_english else '地点'}**: {location}")
        if getattr(job, "salary", ""):
            lines.append(f"- **{'Salary' if is_english else '薪资'}**: {job.salary}")
        if getattr(job, "degree", ""):
            lines.append(f"- **{'Degree' if is_english else '学历要求'}**: {job.degree}")
        if getattr(job, "published_at", ""):
            lines.append(f"- **{'Published' if is_english else '发布日期'}**: {job.published_at}")
        lines.append(f"- **{'Source' if is_english else '来源'}**: {job.source}")
        lines.append(f"- **{'Reason' if is_english else '推荐理由'}**: {match.reason}")
        if match.pending:
            lines.append(f"- **{'To verify' if is_english else '待确认'}**: {match.pending}")
        lines.append(f"- **{'Résumé evidence' if is_english else '简历依据'}**: {match.resume_evidence}")
        lines.append(f"- **{'Posting URL' if is_english else '职位链接'}**: {job.url}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def export_results_csv(ranked, language="中文"):
    """Build UTF-8-SIG encoded CSV bytes for spreadsheet import."""
    is_english = language == "English"
    headers = (
        ["Score", "Title", "Company", "Location", "Source", "Has Full JD", "Reason", "Pending", "Resume Evidence", "URL", "Salary", "Degree", "Published"]
        if is_english
        else ["匹配分", "职位名称", "公司", "地点", "来源", "含完整JD", "匹配理由", "待确认项", "简历依据", "原文链接", "薪资", "学历要求", "发布日期"]
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for job, match in ranked:
        has_jd = ("Yes" if job.description else "No") if is_english else ("是" if job.description else "否")
        writer.writerow([
            match.score,
            job.title,
            job.company,
            job.location,
            job.source,
            has_jd,
            match.reason,
            match.pending,
            match.resume_evidence,
            job.url,
            getattr(job, "salary", ""),
            getattr(job, "degree", ""),
            getattr(job, "published_at", ""),
        ])
    return buffer.getvalue().encode("utf-8-sig")


def export_diagnosis_markdown(job, match, diagnosis_result, language="中文"):
    """Build a structured bilingual Markdown report for a single-job deep diagnosis."""
    is_english = language == "English"
    diagnosis = diagnosis_result.diagnosis
    location = job.location or ("Location not listed" if is_english else "地点未注明")
    severity_labels = (
        {"high": "High", "medium": "Medium", "low": "Low"}
        if is_english
        else {"high": "高", "medium": "中", "low": "低"}
    )

    lines = [
        f"# {'Job Deep Diagnosis & Tailoring Report' if is_english else '单岗深度诊断与简历定制报告'}",
        "",
        f"- **{'Role' if is_english else '目标岗位'}**: {job.title}",
        f"- **{'Company' if is_english else '招聘公司'}**: {job.company}",
        f"- **{'Location' if is_english else '地点'}**: {location}",
        f"- **{'Source' if is_english else '来源'}**: {job.source}",
    ]
    if match is not None:
        lines.append(f"- **{'Match Score' if is_english else '初筛匹配度'}**: {match.score}/100")
    lines.extend([
        f"- **{'Posting URL' if is_english else '职位链接'}**: {job.url}",
        "",
        f"## {'Overall Assessment' if is_english else '综合评估'}",
        "",
        diagnosis.summary or ("No summary provided." if is_english else "暂无总评。"),
        "",
    ])

    if diagnosis_result.warnings:
        lines.append(f"## {'Verification Notes' if is_english else '核验提示'}")
        lines.append("")
        for note in diagnosis_result.warnings:
            lines.append(f"- {note}")
        lines.append("")

    lines.append(f"## {'Matched Strengths' if is_english else '核心匹配优势'}")
    lines.append("")
    if not diagnosis.strengths:
        lines.append("- None verified." if is_english else "- 暂无通过原文校验的匹配优势。")
    for item in diagnosis.strengths:
        lines.append(f"- **{item.requirement}**: {item.explanation}")
        lines.append(f"  - *{'Résumé evidence' if is_english else '简历依据'}*: {item.resume_evidence}")
    lines.append("")

    lines.append(f"## {'Skill Gaps & Action Plan' if is_english else '差距分析与补救建议'}")
    lines.append("")
    if not diagnosis.gaps:
        lines.append("- No significant gaps identified." if is_english else "- 暂未发现明显硬性差距。")
    for item in diagnosis.gaps:
        sev = severity_labels.get(item.severity, item.severity)
        lines.append(f"- **[{sev}] {item.requirement}**: {item.action_advice}")
    lines.append("")

    lines.append(f"## {'Grounded Résumé Rewrites' if is_english else '防幻觉简历改写建议'}")
    lines.append("")
    if not diagnosis.rewrites:
        lines.append("- No verified rewrite suggestions." if is_english else "- 暂无通过原文校验的改写建议。")
    for idx, item in enumerate(diagnosis.rewrites, start=1):
        lines.append(f"### {idx}. {'Tailoring Suggestion' if is_english else '改写建议'}")
        lines.append(f"- **{'Original excerpt' if is_english else '简历原文'}**: {item.original_excerpt}")
        lines.append(f"- **{'Suggested rewrite' if is_english else '建议改写'}**: {item.suggested_rewrite}")
        lines.append(f"- **{'Rationale' if is_english else '调整说明'}**: {item.rationale}")
        lines.append("")

    lines.append(f"## {'Tailored Interview Questions' if is_english else '定向面试预演题'}")
    lines.append("")
    if not diagnosis.interview_questions:
        lines.append("- None." if is_english else "- 暂无。")
    for idx, item in enumerate(diagnosis.interview_questions, start=1):
        lines.append(f"{idx}. **{item.question}** ({item.focus_area})")
        lines.append(f"   - **{'Answer angle' if is_english else '作答切入点'}**: {item.answer_angle}")
        if item.resume_evidence:
            lines.append(f"   - **{'Résumé evidence' if is_english else '关联经历'}**: {item.resume_evidence}")
    lines.append("")

    lines.append(f"## {'HR Outreach Drafts' if is_english else 'HR 沟通开场白草稿'}")
    lines.append("")
    if diagnosis.outreach_message_zh:
        lines.append(f"### {'Chinese' if is_english else '中文版本'}")
        lines.append(diagnosis.outreach_message_zh)
        lines.append("")
    if diagnosis.outreach_message_en:
        lines.append(f"### {'English' if is_english else '英文版本'}")
        lines.append(diagnosis.outreach_message_en)
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
