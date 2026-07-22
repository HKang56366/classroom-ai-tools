"""여러 문서 형식(hwpx, docx, pdf, txt)에서 텍스트를 추출하는 모듈."""
from __future__ import annotations

import io
import os
import tempfile


def extract_text(filename: str, content: bytes) -> str:
    ext = os.path.splitext(filename)[1].lower()

    if ext == ".txt":
        return content.decode("utf-8-sig", errors="replace")

    if ext == ".docx":
        return _extract_docx(content)

    if ext == ".pdf":
        return _extract_pdf(content)

    if ext == ".hwpx":
        return _extract_hwpx(content)

    if ext == ".hwp":
        raise ValueError(
            "레거시 .hwp 형식은 이 앱에서 직접 지원하지 않습니다. "
            "한글 프로그램에서 '다른 이름으로 저장'으로 .hwpx, .docx, 또는 .pdf로 변환 후 업로드해주세요."
        )

    raise ValueError(f"지원하지 않는 파일 형식입니다: {ext}")


def _extract_docx(content: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(content))
    parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text.strip())
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    parts.append(cell.text.strip())
    return "\n".join(parts)


def _extract_pdf(content: bytes) -> str:
    import pdfplumber

    parts = []
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            if t.strip():
                parts.append(t.strip())
    return "\n".join(parts)


def _extract_hwpx(content: bytes) -> str:
    from hwpx import HwpxDocument

    with tempfile.NamedTemporaryFile(suffix=".hwpx", delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        doc = HwpxDocument.open(tmp_path)
        return doc.export_text()
    finally:
        os.unlink(tmp_path)
