from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from docx import Document
from pypdf import PdfReader

SUPPORTED_RESUME_EXTENSIONS = (".pdf", ".docx", ".txt", ".md")
_LOW_TEXT_PDF_CHAR_THRESHOLD = 80


@dataclass(frozen=True)
class ResumeExtraction:
    """Structured result from extracting text and diagnostics from a résumé file."""

    text: str
    file_type: str
    unit_count: int
    warnings: tuple[str, ...] = ()


def extract_resume_text(pdf_bytes: bytes) -> str:
    """Return text from the PDF's text layer in page order."""
    with BytesIO(pdf_bytes) as pdf_file:
        reader = PdfReader(pdf_file)
        if reader.is_encrypted:
            try:
                if reader.decrypt("") == 0:
                    raise ValueError("PDF 文件已加密，无法直接读取。")
            except Exception as error:
                raise ValueError("PDF 文件已加密，无法直接读取。") from error
        pages = [(page.extract_text() or "").strip() for page in reader.pages]

    return "\n\n".join(text for text in pages if text)


def _extract_docx_text(docx_bytes: bytes) -> tuple[str, int]:
    with BytesIO(docx_bytes) as docx_file:
        document = Document(docx_file)

    blocks: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            blocks.append(text)

    seen_cells: set[int] = set()
    for table in document.tables:
        for row in table.rows:
            row_cells: list[str] = []
            for cell in row.cells:
                cell_id = id(cell._tc)
                if cell_id in seen_cells:
                    continue
                seen_cells.add(cell_id)
                cell_text = " ".join(part.strip() for part in cell.text.splitlines() if part.strip())
                if cell_text:
                    row_cells.append(cell_text)
            if row_cells:
                blocks.append(" | ".join(row_cells))

    unit_count = len(document.paragraphs) + len(document.tables)
    return "\n\n".join(blocks), unit_count


def _decode_plain_text(raw_bytes: bytes) -> str:
    if b"\x00" in raw_bytes:
        raise ValueError("文件内容包含二进制数据，无法按纯文本简历解析。")
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("文本简历编码不受支持，请保存为 UTF-8 或 GB18030 后重试。")


def extract_resume_from_file(file_bytes: bytes, filename: str) -> ResumeExtraction:
    """Extract résumé text and diagnostics from PDF, DOCX, TXT, or MD bytes."""
    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_RESUME_EXTENSIONS:
        supported = ", ".join(SUPPORTED_RESUME_EXTENSIONS)
        raise ValueError(f"不支持的简历格式「{ext or '未知'}」，当前支持：{supported}")

    file_type = ext.lstrip(".")
    if not file_bytes:
        return ResumeExtraction("", file_type, 0, ())

    warnings: list[str] = []
    if ext == ".pdf":
        with BytesIO(file_bytes) as pdf_file:
            reader = PdfReader(pdf_file)
            if reader.is_encrypted:
                try:
                    if reader.decrypt("") == 0:
                        raise ValueError("PDF 文件已加密，请先取消密码保护后再上传。")
                except Exception as error:
                    raise ValueError("PDF 文件已加密，请先取消密码保护后再上传。") from error
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
            unit_count = len(reader.pages)
        text = "\n\n".join(page for page in pages if page)
        non_space_chars = len("".join(text.split()))
        if unit_count > 0 and 0 < non_space_chars < _LOW_TEXT_PDF_CHAR_THRESHOLD:
            warnings.append(
                "PDF 提取到的有效文字较少，可能包含扫描图片或特殊排版，建议先核对或改用 DOCX/TXT 版本。"
            )
        return ResumeExtraction(text, file_type, unit_count, tuple(warnings))

    if ext == ".docx":
        text, unit_count = _extract_docx_text(file_bytes)
        return ResumeExtraction(text, file_type, unit_count, tuple(warnings))

    decoded = _decode_plain_text(file_bytes).strip()
    lines = [line for line in decoded.splitlines() if line.strip()]
    return ResumeExtraction(decoded, file_type, len(lines), tuple(warnings))
