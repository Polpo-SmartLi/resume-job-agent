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
        ["Score", "Title", "Company", "Location", "Source", "Has Full JD", "Reason", "Pending", "Resume Evidence", "URL"]
        if is_english
        else ["匹配分", "职位名称", "公司", "地点", "来源", "含完整JD", "匹配理由", "待确认项", "简历依据", "原文链接"]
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
        ])
    return buffer.getvalue().encode("utf-8-sig")
