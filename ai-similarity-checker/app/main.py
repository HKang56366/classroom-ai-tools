"""AI 유사도 검사 앱.

학생 제출 과제(hwpx/docx/pdf/txt)와 여러 AI가 생성한 답안을 비교해
텍스트 유사도를 계산하고 AI 사용 의심도를 판정한다.
"""
from __future__ import annotations

import csv
import io
import os
import uuid
from datetime import datetime

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse

from app.extract import extract_text
from app.similarity import combined_similarity

app = FastAPI(title="AI 유사도 검사기")

JOBS: dict[str, dict] = {}

import html as _html


def esc(s) -> str:
    return _html.escape(str(s))


PAGE_HEAD = """
<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI 유사도 검사기</title>
<style>
body{font-family:'Noto Sans KR',system-ui,sans-serif;max-width:1100px;margin:32px auto;padding:0 16px;color:#222}
h1{font-size:22px} h2{font-size:18px;margin-top:32px}
table{border-collapse:collapse;width:100%;margin-top:8px;font-size:13px}
th,td{border:1px solid #ddd;padding:6px 8px;text-align:center}
th{background:#f4f4f8}
td:first-child, th:first-child{text-align:left}
.risk-high{color:#c0392b;font-weight:700;background:#fdecea}
.risk-mid{color:#b8860b;font-weight:600;background:#fef8e8}
.risk-low{color:#2a7a2a;font-weight:600}
form{border:1px solid #ddd;padding:16px;border-radius:8px;background:#fafaff}
label{display:block;margin:14px 0 4px;font-weight:600}
input[type=file]{display:block}
.hint{color:#777;font-size:13px;margin:2px 0 0}
button{margin-top:18px;padding:8px 18px;background:#4b4bde;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:15px}
button:hover{background:#3a3ac0}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;background:#eee;font-size:12px;margin-left:6px}
a.btn{display:inline-block;margin-top:12px;padding:6px 14px;background:#eee;border-radius:6px;text-decoration:none;color:#222}
.small{color:#777;font-size:13px}
</style></head><body>
"""
PAGE_TAIL = "</body></html>"

SUPPORTED_EXT = {".txt", ".docx", ".pdf", ".hwpx"}


def risk_class(score: float) -> str:
    if score >= 75:
        return "risk-high"
    if score >= 50:
        return "risk-mid"
    return "risk-low"


def risk_label(score: float) -> str:
    if score >= 75:
        return "높음"
    if score >= 50:
        return "보통"
    return "낮음"


@app.get("/healthz")
def healthz():
    return {"ok": True, "role": "ai-similarity-checker"}


@app.get("/", response_class=HTMLResponse)
def index():
    body = """
    <h1>🕵️ AI 유사도 검사기</h1>
    <p class="small">학생 제출 과제와 AI(Claude/GPT/Gemini/Grok 등)가 작성한 참고 답안들을 비교해
    텍스트 유사도를 계산합니다. 지원 형식: .hwpx, .docx, .pdf, .txt
    (레거시 .hwp는 먼저 .hwpx/.docx/.pdf로 변환해주세요.)</p>
    <form action="/analyze" method="post" enctype="multipart/form-data">
      <label>1) AI 참고 답안 파일들 (2개 이상, 여러 개 선택 가능)</label>
      <input type="file" name="ai_files" accept=".txt,.docx,.pdf,.hwpx" multiple required>
      <p class="hint">파일명이 그대로 AI 이름으로 표시됩니다. 예: claude.txt, gpt.txt, gemini.txt, grok.txt</p>

      <label>2) 학생 제출물 파일들 (여러 개 선택 가능)</label>
      <input type="file" name="student_files" accept=".txt,.docx,.pdf,.hwpx" multiple required>
      <p class="hint">파일명이 학생 식별자로 표시됩니다. 예: 20250101_홍길동.docx</p>

      <button type="submit">유사도 분석하기</button>
    </form>
    """
    return PAGE_HEAD + body + PAGE_TAIL


def _basename_no_ext(filename: str) -> str:
    return os.path.splitext(os.path.basename(filename))[0]


@app.post("/analyze", response_class=HTMLResponse)
async def analyze_endpoint(
    ai_files: list[UploadFile] = File(...),
    student_files: list[UploadFile] = File(...),
):
    def error_page(msg: str) -> HTMLResponse:
        return HTMLResponse(PAGE_HEAD + f"<h1>⚠️ 오류</h1><p>{esc(msg)}</p>" + '<a class="btn" href="/">← 돌아가기</a>' + PAGE_TAIL)

    if len(ai_files) < 2:
        return error_page("AI 참고 답안은 2개 이상 업로드해주세요.")
    if not student_files:
        return error_page("학생 제출물 파일을 1개 이상 업로드해주세요.")

    ai_texts: dict[str, str] = {}
    for f in ai_files:
        content = await f.read()
        if not content:
            return error_page(f"AI 답안 파일 '{f.filename}'이 빈 파일입니다.")
        try:
            text = extract_text(f.filename, content)
        except ValueError as e:
            return error_page(f"'{f.filename}' 처리 중 오류: {e}")
        if not text.strip():
            return error_page(f"AI 답안 파일 '{f.filename}'에서 텍스트를 추출하지 못했습니다.")
        ai_texts[_basename_no_ext(f.filename)] = text

    student_texts: dict[str, str] = {}
    for f in student_files:
        content = await f.read()
        if not content:
            return error_page(f"학생 제출물 '{f.filename}'이 빈 파일입니다.")
        try:
            text = extract_text(f.filename, content)
        except ValueError as e:
            return error_page(f"'{f.filename}' 처리 중 오류: {e}")
        if not text.strip():
            return error_page(f"학생 제출물 '{f.filename}'에서 텍스트를 추출하지 못했습니다.")
        student_texts[_basename_no_ext(f.filename)] = text

    ai_names = list(ai_texts.keys())
    results = []
    for student, s_text in student_texts.items():
        per_ai = {}
        for ai_name, ai_text in ai_texts.items():
            per_ai[ai_name] = combined_similarity(s_text, ai_text)
        scores = {ai_name: v["combined"] for ai_name, v in per_ai.items()}
        max_ai = max(scores, key=scores.get)
        max_score = scores[max_ai]
        avg_score = round(sum(scores.values()) / len(scores), 1)
        results.append({"student": student, "per_ai": per_ai, "max_ai": max_ai, "max_score": max_score, "avg_score": avg_score})

    results.sort(key=lambda r: r["max_score"], reverse=True)

    summary = generate_summary(results, ai_names)

    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = {"created": datetime.utcnow().isoformat(), "ai_names": ai_names, "results": results, "summary": summary}

    return HTMLResponse(render_results(job_id, ai_names, results, summary))


def generate_summary(results: list[dict], ai_names: list[str]) -> dict:
    if not results:
        return {"text": "분석 결과가 없습니다."}

    avg_of_avgs = round(sum(r["avg_score"] for r in results) / len(results), 1)
    max_score = max(r["max_score"] for r in results)
    min_score = min(r["max_score"] for r in results)
    top_students = [r for r in results if r["max_score"] == max_score]
    bottom_students = [r for r in results if r["max_score"] == min_score]

    high_risk = [r for r in results if r["max_score"] >= 75]
    mid_risk = [r for r in results if 50 <= r["max_score"] < 75]

    parts = []
    parts.append(f"전체 {len(results)}명 제출물과 AI 참고 답안({', '.join(ai_names)}) 간의 평균 유사도는 {avg_of_avgs}%입니다.")

    if len(top_students) == 1:
        r = top_students[0]
        parts.append(f"AI 답안과 가장 유사한 제출물은 '{r['student']}'(최고 유사도 {r['max_score']}%, {r['max_ai']} 답안과 유사)입니다.")
    else:
        names = ", ".join(r["student"] for r in top_students)
        parts.append(f"AI 답안과 가장 유사한 제출물은 {len(top_students)}건으로, {names}이며 유사도는 {max_score}%로 동일하게 가장 높았습니다.")

    if high_risk:
        names = ", ".join(r["student"] for r in high_risk)
        parts.append(f"유사도 75% 이상으로 AI 사용 의심도가 '높음'인 제출물은 {len(high_risk)}건({names})입니다.")
    elif mid_risk:
        parts.append(f"유사도 50~75%인 '보통' 수준 제출물이 {len(mid_risk)}건 있어 참고 확인이 필요합니다.")
    else:
        parts.append("75% 이상의 높은 유사도를 보인 제출물은 없었습니다.")

    if min_score != max_score:
        if len(bottom_students) == 1:
            r = bottom_students[0]
            parts.append(f"가장 독립적으로 작성된 것으로 보이는 제출물은 '{r['student']}'(최고 유사도 {r['max_score']}%)입니다.")
        else:
            names = ", ".join(r["student"] for r in bottom_students)
            parts.append(f"가장 독립적으로 작성된 것으로 보이는 제출물은 {len(bottom_students)}건으로, {names}입니다.")

    return {"text": " ".join(parts)}


def render_results(job_id: str, ai_names: list[str], results: list[dict], summary: dict) -> str:
    ai_header_cells = "".join(f"<th>{esc(n)}</th>" for n in ai_names)

    rows = []
    for r in results:
        ai_cells = "".join(f"<td class='{risk_class(r['per_ai'][n]['combined'])}'>{r['per_ai'][n]['combined']}%</td>" for n in ai_names)
        rows.append(
            f"<tr><td>{esc(r['student'])}</td>{ai_cells}"
            f"<td class='{risk_class(r['max_score'])}'>{r['max_score']}% ({esc(r['max_ai'])})</td>"
            f"<td>{r['avg_score']}%</td>"
            f"<td class='{risk_class(r['max_score'])}'>{risk_label(r['max_score'])}</td></tr>"
        )

    body = f"""
    <h1>🕵️ 분석 결과 <span class="badge">학생 {len(results)}명</span>
    <span class="badge">AI 답안 {len(ai_names)}종</span></h1>

    <p><a class="btn" href="/report/{job_id}.csv">📥 전체 리포트 CSV 다운로드</a>
    <a class="btn" href="/">← 새로 분석</a></p>

    <h2>📝 요약</h2>
    <div style="background:#f4f4ff;border:1px solid #ddd;border-radius:8px;padding:14px 18px;line-height:1.7">
    <p>{esc(summary['text'])}</p>
    </div>

    <h2>학생별 유사도 (최고 유사도 높은 순)</h2>
    <table>
    <tr><th>학생</th>{ai_header_cells}<th>최고 유사도</th><th>평균 유사도</th><th>AI 사용 의심도</th></tr>
    {''.join(rows)}
    </table>
    <p class="small">유사도: TF-IDF 코사인(50%) + 문자 n-gram 자카드(30%) + 시퀀스 유사도(20%) 가중 평균.
    참고 지표이며 표절/AI사용을 100% 단정하지 않습니다.</p>
    """
    return PAGE_HEAD + body + PAGE_TAIL


@app.get("/report/{job_id}.csv")
def download_report(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        return JSONResponse({"error": "job not found"}, status_code=404)

    ai_names = job["ai_names"]
    results = job["results"]

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["=== 요약 ==="])
    writer.writerow([job["summary"]["text"]])
    writer.writerow([])
    writer.writerow(["=== 학생별 유사도 ==="])
    writer.writerow(["학생"] + ai_names + ["최고유사도(%)", "최고유사AI", "평균유사도(%)", "의심도"])
    for r in results:
        row = [r["student"]] + [r["per_ai"][n]["combined"] for n in ai_names]
        row += [r["max_score"], r["max_ai"], r["avg_score"], risk_label(r["max_score"])]
        writer.writerow(row)

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=ai_similarity_report_{job_id}.csv"},
    )
