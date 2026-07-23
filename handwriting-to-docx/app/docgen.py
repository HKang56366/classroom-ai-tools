"""추출된 텍스트를 .docx 문서로 생성하는 모듈."""
from __future__ import annotations

import io

from docx import Document
from docx.shared import Pt


def build_docx(title: str, text: str) -> bytes:
    doc = Document()

    heading = doc.add_heading(title, level=1)

    for para in text.split("\n"):
        para = para.rstrip()
        if para.startswith("--- 페이지"):
            doc.add_heading(para.strip("- ").strip(), level=2)
            continue
        p = doc.add_paragraph(para)
        for run in p.runs:
            run.font.size = Pt(11)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()
