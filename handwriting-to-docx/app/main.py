"""손글씨 과제(jpeg/png/pdf) → 타이핑된 Word(.docx) 변환 앱.

Vertex AI Gemini를 이용해 손글씨 이미지를 텍스트로 옮기고, python-docx로
편집 가능한 워드 문서를 생성한다.
"""
from __future__ import annotations

import html
import io
import os
import uuid
import zipfile
from datetime import datetime

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse

from app.ocr import extract_text_from_file
from app.docgen import build_docx

app = FastAPI(title="손글씨 → Word 변환기")

JOBS: dict[str, dict] = {}


def esc(s) -> str:
    return html.escape(str(s))


PAGE_HEAD = """
<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>손글씨 → Word 변환기</title>
<style>
body{font-family:'Noto Sans KR',system-ui,sans-serif;max-width:900px;margin:32px auto;padding:0 16px;color:#222}
h1{font-size:22px} h2{font-size:17px;margin-top:28px}
form{border:1px solid #ddd;padding:16px;border-radius:8px;background:#fafaff}
label{display:block;margin:14px 0 4px;font-weight:600}
input[type=file]{display:block}
.hint{color:#777;font-size:13px;margin:2px 0 0}
button{margin-top:18px;padding:8px 18px;background:#4b4bde;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:15px}
button:hover{background:#3a3ac0}
a.btn{display:inline-block;margin:8px 8px 8px 0;padding:6px 14px;background:#eee;border-radius:6px;text-decoration:none;color:#222}
.small{color:#777;font-size:13px}
.item{border:1px solid #ddd;border-radius:8px;padding:14px;margin-top:14px;background:#fcfcff}
.item h3{margin:0 0 8px;font-size:15px}
pre{white-space:pre-wrap;font-family:'Noto Sans KR',sans-serif;font-size:13.5px;background:#f7f7fb;padding:10px;border-radius:6px;max-height:260px;overflow:auto}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;background:#eee;font-size:12px;margin-left:6px}
</style></head><body>
"""
PAGE_TAIL = "</body></html>"


@app.get("/healthz")
def healthz():
    return {"ok": True, "role": "handwriting-to-docx"}


@app.get("/", response_class=HTMLResponse)
def index():
    body = """
    <h1>✍️ 손글씨 과제 → Word 변환기</h1>
    <p class="small">학생이 jpeg/png 사진이나 pdf로 제출한 손글씨 과제를 업로드하면,
    Vertex AI Gemini가 내용을 읽어 타이핑된 텍스트로 옮기고 편집 가능한 .docx 파일로 만들어줍니다.
    (수식 기호, IPA 음성기호 포함 인식 가능하지만 100% 정확하지 않을 수 있어 검토를 권장합니다.)</p>
    <form action="/convert" method="post" enctype="multipart/form-data">
      <label>과제 파일들 (여러 개 선택 가능, .jpg/.jpeg/.png/.pdf)</label>
      <input type="file" name="files" accept=".jpg,.jpeg,.png,.pdf" multiple required>
      <p class="hint">파일명이 학생/과제 식별자로 사용됩니다. 예: 20250101_홍길동.pdf</p>
      <button type="submit">변환하기</button>
    </form>
    """
    return PAGE_HEAD + body + PAGE_TAIL


def _basename_no_ext(filename: str) -> str:
    return os.path.splitext(os.path.basename(filename))[0]


@app.post("/convert", response_class=HTMLResponse)
async def convert_endpoint(files: list[UploadFile] = File(...)):
    def error_page(msg: str) -> HTMLResponse:
        return HTMLResponse(
            PAGE_HEAD
            + f"<h1>⚠️ 오류</h1><p>{esc(msg)}</p>"
            + '<a class="btn" href="/">← 돌아가기</a>'
            + PAGE_TAIL
        )

    if not files:
        return error_page("파일을 1개 이상 업로드해주세요.")

    results = []
    for f in files:
        content = await f.read()
        if not content:
            return error_page(f"'{f.filename}'이 빈 파일입니다.")
        name = _basename_no_ext(f.filename)
        try:
            text = extract_text_from_file(f.filename, content)
        except ValueError as e:
            return error_page(f"'{f.filename}' 처리 중 오류: {e}")
        except Exception as e:
            return error_page(f"'{f.filename}' 변환 중 오류가 발생했습니다: {e}")

        if not text.strip():
            return error_page(f"'{f.filename}'에서 텍스트를 인식하지 못했습니다.")

        docx_bytes = build_docx(name, text)
        results.append({"name": name, "text": text, "docx_bytes": docx_bytes})

    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = {"created": datetime.utcnow().isoformat(), "results": results}

    return HTMLResponse(render_results(job_id, results))


def render_results(job_id: str, results: list[dict]) -> str:
    items = []
    for i, r in enumerate(results):
        preview = r["text"][:1500] + ("…" if len(r["text"]) > 1500 else "")
        items.append(
            f"""
            <div class="item">
            <h3>📄 {esc(r['name'])}</h3>
            <a class="btn" href="/download/{job_id}/{i}">📥 .docx 다운로드</a>
            <pre>{esc(preview)}</pre>
            </div>
            """
        )

    body = f"""
    <h1>✅ 변환 완료 <span class="badge">{len(results)}건</span></h1>
    <p><a class="btn" href="/download-all/{job_id}">📦 전체 zip으로 한번에 다운로드</a>
    <a class="btn" href="/">← 새로 변환</a></p>
    {''.join(items)}
    <p class="small">⚠️ AI 인식 결과이므로 특수 기호(IPA 등)나 일부 단어는 오인식될 수 있습니다.
    다운로드 후 원본과 대조하여 검토해주세요.</p>
    """
    return PAGE_HEAD + body + PAGE_TAIL


@app.get("/download/{job_id}/{index}")
def download_one(job_id: str, index: int):
    job = JOBS.get(job_id)
    if not job or index >= len(job["results"]):
        return JSONResponse({"error": "not found"}, status_code=404)
    r = job["results"][index]
    return StreamingResponse(
        io.BytesIO(r["docx_bytes"]),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={r['name']}.docx"},
    )


@app.get("/download-all/{job_id}")
def download_all(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        return JSONResponse({"error": "not found"}, status_code=404)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for r in job["results"]:
            zf.writestr(f"{r['name']}.docx", r["docx_bytes"])
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename=converted_docs_{job_id}.zip"},
    )
