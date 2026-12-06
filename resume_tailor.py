"""Generate tailored Markdown and DOCX résumés from user-accepted grounded rewrites."""

from io import BytesIO
import re

from docx import Document


def _replace_whitespace_tolerant(text: str, excerpt: str, replacement: str) -> tuple[str, bool]:
    tokens = excerpt.split()
    if not tokens:
        return text, False
    # Allow flexible whitespace/newlines between tokens when source came from PDF line wraps.
    pattern = r"\s+".join(re.escape(token) for token in tokens)
    updated, count = re.subn(pattern, lambda _m: replacement, text, count=1)
    if count:
        return updated, True

    compact_chars = [re.escape(ch) for ch in "".join(tokens)]
    if len(compact_chars) >= 2:
        char_pattern = r"\s*".join(compact_chars)
        updated, count = re.subn(char_pattern, lambda _m: replacement, text, count=1)
        if count:
            return updated, True
    return text, False


def apply_verified_rewrites(resume_text: str, accepted_rewrites: list) -> tuple[str, int, list[str]]:
    """Apply user-accepted rewrites conservatively to résumé text."""
    current = resume_text or ""
    applied = 0
    unapplied: list[str] = []

    for item in accepted_rewrites:
        original = (getattr(item, "original_excerpt", "") or "").strip()
        suggested = (getattr(item, "suggested_rewrite", "") or "").strip()
        if not original or not suggested:
            continue
        if original in current:
            current = current.replace(original, suggested, 1)
            applied += 1
            continue
        updated, matched = _replace_whitespace_tolerant(current, original, suggested)
        if matched:
            current = updated
            applied += 1
        else:
            unapplied.append(original)

    return current, applied, unapplied


def build_tailored_resume_markdown(
    tailored_text: str,
    job,
    applied_count: int,
    language: str = "中文",
) -> str:
    """Wrap tailored résumé text in a clean Markdown document."""
    is_english = language == "English"
    header = (
        f"<!-- Tailored for: {job.title} @ {job.company} | Applied verified edits: {applied_count} -->"
        if is_english
        else f"<!-- 定向投递岗位：{job.title} @ {job.company} | 已应用已核验改写：{applied_count} 条 -->"
    )
    return f"{header}\n\n{tailored_text.strip()}\n"


def build_tailored_resume_docx(
    tailored_text: str,
    job,
    language: str = "中文",
) -> bytes:
    """Render tailored résumé text into a clean in-memory DOCX document."""
    is_english = language == "English"
    document = Document()
    subtitle = (
        f"Tailored Résumé Draft — {job.title} ({job.company})"
        if is_english
        else f"定向投递简历版本 — {job.title}（{job.company}）"
    )
    note = document.add_paragraph(subtitle)
    if note.runs:
        note.runs[0].italic = True

    for raw_block in (tailored_text or "").splitlines():
        line = raw_block.strip()
        if not line:
            continue
        if line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("### "):
            document.add_heading(line[4:].strip(), level=3)
        elif line.startswith(("- ", "* ", "• ")):
            document.add_paragraph(line[2:].strip(), style="List Bullet")
        else:
            document.add_paragraph(line)

    buf = BytesIO()
    document.save(buf)
    return buf.getvalue()
