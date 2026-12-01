from io import BytesIO

from pypdf import PdfReader


def extract_resume_text(pdf_bytes: bytes) -> str:
    """Return text from the PDF's text layer in page order."""
    with BytesIO(pdf_bytes) as pdf_file:
        reader = PdfReader(pdf_file)
        pages = [(page.extract_text() or "").strip() for page in reader.pages]

    return "\n\n".join(text for text in pages if text)
