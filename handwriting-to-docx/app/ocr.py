"""Vertex AI Gemini를 이용한 손글씨 이미지 → 텍스트 OCR 모듈."""
from __future__ import annotations

import os
import subprocess
import tempfile

import vertexai
from vertexai.generative_models import GenerativeModel, Part

PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
LOCATION = os.environ.get("VERTEX_LOCATION", "us-central1")
MODEL_NAME = os.environ.get("OCR_MODEL", "gemini-2.5-flash")

_initialized = False
_model = None


def _get_model() -> GenerativeModel:
    global _initialized, _model
    if not _initialized:
        if not PROJECT:
            raise RuntimeError("GOOGLE_CLOUD_PROJECT 환경변수가 필요합니다.")
        vertexai.init(project=PROJECT, location=LOCATION)
        _model = GenerativeModel(MODEL_NAME)
        _initialized = True
    return _model


OCR_PROMPT = """당신은 학생이 손으로 쓴 과제(주로 언어학/형태론/음운론 과제)를 정확하게 타이핑된 텍스트로
옮기는 전문 필사자입니다. 아래 이미지를 보고 다음 규칙에 따라 텍스트로 변환하세요.

규칙:
1. 손글씨 내용을 최대한 정확하게 그대로 옮겨 적으세요. 철자나 표현을 임의로 고치지 마세요.
2. 문단/줄바꿈 구조를 원본과 비슷하게 유지하세요.
3. 국제음성기호(IPA, 예: ʃ, θ, ŋ 등) 나 특수 언어학 기호가 있으면 유니코드 문자로 최대한 정확히 표기하세요.
4. 손으로 그린 나무 구조도(tree diagram), 도표, 그림은 텍스트로 옮길 수 없으니
   "[그림: 나무 구조도 - OOO를 분석한 도식]" 처럼 대괄호로 간단히 설명만 남기세요.
5. 문제 번호(예: Exercise 6, 22-5 등)가 보이면 그대로 유지하세요.
6. 다른 설명이나 메타 코멘트 없이, 변환된 본문 내용만 출력하세요.
"""


def image_to_text(image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    model = _get_model()
    part = Part.from_data(data=image_bytes, mime_type=mime_type)
    response = model.generate_content([OCR_PROMPT, part])
    return response.text.strip()


def pdf_to_page_images(pdf_bytes: bytes, dpi: int = 200) -> list[bytes]:
    """PDF를 페이지별 PNG 이미지 bytes 리스트로 변환 (pdftoppm 사용)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "input.pdf")
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)

        out_prefix = os.path.join(tmpdir, "page")
        subprocess.run(
            ["pdftoppm", "-png", "-r", str(dpi), pdf_path, out_prefix],
            check=True,
            capture_output=True,
        )

        page_files = sorted(
            f for f in os.listdir(tmpdir) if f.startswith("page") and f.endswith(".png")
        )
        images = []
        for fn in page_files:
            with open(os.path.join(tmpdir, fn), "rb") as f:
                images.append(f.read())
        return images


def extract_text_from_file(filename: str, content: bytes) -> str:
    """파일(jpeg/png/pdf)에서 손글씨 텍스트를 추출한다. PDF는 페이지별로 처리 후 합친다."""
    ext = os.path.splitext(filename)[1].lower()

    if ext in (".jpg", ".jpeg"):
        return image_to_text(content, "image/jpeg")
    if ext == ".png":
        return image_to_text(content, "image/png")

    if ext == ".pdf":
        page_images = pdf_to_page_images(content)
        if not page_images:
            raise ValueError("PDF에서 페이지 이미지를 추출하지 못했습니다.")
        texts = []
        for i, img_bytes in enumerate(page_images, start=1):
            page_text = image_to_text(img_bytes, "image/png")
            texts.append(f"--- 페이지 {i} ---\n{page_text}")
        return "\n\n".join(texts)

    raise ValueError(f"지원하지 않는 파일 형식입니다: {ext} (지원: .jpg, .jpeg, .png, .pdf)")
