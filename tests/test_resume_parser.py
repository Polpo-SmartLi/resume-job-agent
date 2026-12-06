from io import BytesIO
from types import SimpleNamespace

from docx import Document
import pytest

import resume_parser


def _build_docx_bytes():
    doc = Document()
    doc.add_paragraph("张三")
    doc.add_paragraph("精通 Python 与 FastAPI 微服务开发，熟悉 PostgreSQL 优化。")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "学校"
    table.cell(0, 1).text = "清华大学"
    # Merge second row horizontally to verify deduplication of merged XML cells.
    merged = table.cell(1, 0).merge(table.cell(1, 1))
    merged.text = "实习经历：后端开发工程师"
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_extract_txt_utf8_and_gb18030():
    utf8_text = "张三\n熟悉 Python、LangChain 与 RAG 检索架构。"
    res_utf8 = resume_parser.extract_resume_from_file(utf8_text.encode("utf-8"), "resume.txt")
    assert res_utf8.file_type == "txt"
    assert "LangChain" in res_utf8.text
    assert res_utf8.unit_count == 2
    assert res_utf8.warnings == ()

    gb_text = "李四\n熟悉嵌入式 C++ 与 RTOS 开发。"
    res_gb = resume_parser.extract_resume_from_file(gb_text.encode("gb18030"), "resume.md")
    assert res_gb.file_type == "md"
    assert "嵌入式" in res_gb.text


def test_extract_docx_paragraphs_and_merged_tables():
    docx_bytes = _build_docx_bytes()
    result = resume_parser.extract_resume_from_file(docx_bytes, "cv.docx")
    assert result.file_type == "docx"
    assert "FastAPI 微服务开发" in result.text
    assert "学校 | 清华大学" in result.text
    assert result.text.count("实习经历：后端开发工程师") == 1


def test_extract_pdf_low_text_scan_warning(monkeypatch):
    fake_reader = SimpleNamespace(
        is_encrypted=False,
        pages=[SimpleNamespace(extract_text=lambda: "短文本简历")],
    )
    monkeypatch.setattr(resume_parser, "PdfReader", lambda _file: fake_reader)
    result = resume_parser.extract_resume_from_file(b"%PDF-1.4 fake", "scan.pdf")
    assert result.file_type == "pdf"
    assert result.text == "短文本简历"
    assert len(result.warnings) == 1
    assert "扫描" in result.warnings[0]


def test_extract_encrypted_pdf_raises(monkeypatch):
    fake_reader = SimpleNamespace(
        is_encrypted=True,
        decrypt=lambda _pwd: 0,
        pages=[],
    )
    monkeypatch.setattr(resume_parser, "PdfReader", lambda _file: fake_reader)
    with pytest.raises(ValueError, match="加密"):
        resume_parser.extract_resume_from_file(b"%PDF-1.4 encrypted", "secret.pdf")


def test_unsupported_extension_and_binary_txt():
    with pytest.raises(ValueError, match="不支持"):
        resume_parser.extract_resume_from_file(b"hello", "resume.rtf")
    with pytest.raises(ValueError, match="二进制"):
        resume_parser.extract_resume_from_file(b"abc\x00def", "bad.txt")
