"""퀴즈 채점 분석 웹앱.

- Aiken 포맷 퀴즈(txt) + 학생 채점 결과(csv) 업로드
- 문제별 정답률 분석
- 학생별 점수/오답 분석
"""
from __future__ import annotations

import csv
import html
import io
import os
import uuid
from datetime import datetime

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse

from app.aiken import parse_aiken
from app.grading import parse_grading_csv, analyze, QuestionStat, StudentStat

app = FastAPI(title="퀴즈 분석기")

JOBS: dict[str, dict] = {}


def esc(s) -> str:
    return html.escape(str(s))


PAGE_HEAD = """
<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>퀴즈 분석기</title>
<style>
body{font-family:'Noto Sans KR',system-ui,sans-serif;max-width:1000px;margin:32px auto;padding:0 16px;color:#222}
h1{font-size:22px} h2{font-size:18px;margin-top:32px}
table{border-collapse:collapse;width:100%;margin-top:8px;font-size:14px}
th,td{border:1px solid #ddd;padding:6px 10px;text-align:left}
th{background:#f4f4f8}
.acc-high{color:#2a7a2a;font-weight:600}
.acc-mid{color:#b8860b;font-weight:600}
.acc-low{color:#c0392b;font-weight:600}
form{border:1px solid #ddd;padding:16px;border-radius:8px;background:#fafaff}
label{display:block;margin:12px 0 4px;font-weight:600}
input[type=file]{display:block}
button{margin-top:16px;padding:8px 18px;background:#4b4bde;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:15px}
button:hover{background:#3a3ac0}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;background:#eee;font-size:12px;margin-left:6px}
a.btn{display:inline-block;margin-top:12px;padding:6px 14px;background:#eee;border-radius:6px;text-decoration:none;color:#222}
.small{color:#777;font-size:13px}
</style></head><body>
"""
PAGE_TAIL = "</body></html>"


def acc_class(acc: float) -> str:
    if acc >= 80:
        return "acc-high"
    if acc >= 50:
        return "acc-mid"
    return "acc-low"


def generate_summary(qs: list[QuestionStat], ss: list[StudentStat]) -> dict:
    student_summary = "채점 데이터가 없습니다."
    if ss:
        avg_acc = sum(s.accuracy for s in ss) / len(ss)
        max_acc = max(s.accuracy for s in ss)
        min_acc = min(s.accuracy for s in ss)
        top_students = [s for s in ss if s.accuracy == max_acc]
        bottom_students = [s for s in ss if s.accuracy == min_acc]

        top_names = ", ".join(s.student_id for s in top_students)
        bottom_names = ", ".join(s.student_id for s in bottom_students)

        parts = []
        parts.append(f"전체 {len(ss)}명의 평균 정답률은 {avg_acc:.1f}%입니다.")
        if len(top_students) == 1:
            parts.append(f"가장 높은 점수를 받은 학생은 '{top_names}'(정답률 {max_acc:.1f}%)입니다.")
        else:
            parts.append(f"가장 높은 점수(정답률 {max_acc:.1f}%)를 받은 학생은 {len(top_students)}명으로, {top_names}입니다.")
        if min_acc != max_acc:
            if len(bottom_students) == 1:
                parts.append(f"가장 낮은 점수를 받은 학생은 '{bottom_names}'(정답률 {min_acc:.1f}%)로, 추가 지도가 필요해 보입니다.")
            else:
                parts.append(f"가장 낮은 점수(정답률 {min_acc:.1f}%)를 받은 학생은 {len(bottom_students)}명으로, {bottom_names}입니다.")
        student_summary = " ".join(parts)

    question_summary = "문항 데이터가 없습니다."
    if qs:
        avg_q_acc = sum(q.accuracy for q in qs) / len(qs)
        min_q_acc = min(q.accuracy for q in qs)
        hardest = [q for q in qs if q.accuracy == min_q_acc]
        sorted_qs = sorted(qs, key=lambda q: q.accuracy)
        n_show = min(5, max(3, len(qs) // 5)) if len(qs) >= 3 else len(qs)
        low_group = sorted_qs[:n_show]

        parts = []
        parts.append(f"전체 {len(qs)}개 문항의 평균 정답률은 {avg_q_acc:.1f}%입니다.")
        if len(hardest) == 1:
            q = hardest[0]
            parts.append(f"가장 어려웠던 문제는 {q.number}번(정답률 {q.accuracy:.1f}%)입니다.")
        else:
            nums = ", ".join(str(q.number) for q in hardest)
            parts.append(f"가장 어려웠던 문제는 {len(hardest)}개로, {nums}번 문항이며 정답률은 {min_q_acc:.1f}%로 동일하게 가장 낮았습니다.")
        if len(low_group) > len(hardest):
            low_desc = ", ".join(f"{q.number}번({q.accuracy:.1f}%)" for q in low_group)
            parts.append(f"정답률이 낮았던 문항들을 폭넓게 보면 {low_desc} 순으로 어려웠습니다.")
        question_summary = " ".join(parts)

    return {"student_summary": student_summary, "question_summary": question_summary}


@app.get("/healthz")
def healthz():
    return {"ok": True, "role": "quiz-analyzer"}


@app.get("/", response_class=HTMLResponse)
def index():
    body = """
    <h1>📊 퀴즈 채점 결과 분석기</h1>
    <p class="small">Aiken 포맷 퀴즈 파일(.txt)과 학생 채점 결과 CSV를 업로드하면
    문제별 정답률, 학생별 점수를 자동으로 분석합니다. CSV 값이 선택지(A/B/C..)든
    정오표시(1/0, O/X 등)든 자동으로 감지합니다.</p>
    <form action="/analyze" method="post" enctype="multipart/form-data">
      <label>1) 퀴즈 문제 파일 (Aiken format, .txt)</label>
      <input type="file" name="quiz_file" accept=".txt" required>
      <label>2) 학생 채점 결과 (.csv)</label>
      <input type="file" name="grading_file" accept=".csv" required>
      <button type="submit">분석하기</button>
    </form>
    """
    return PAGE_HEAD + body + PAGE_TAIL


@app.post("/analyze", response_class=HTMLResponse)
async def analyze_endpoint(quiz_file: UploadFile = File(...), grading_file: UploadFile = File(...)):
    quiz_bytes = await quiz_file.read()
    grading_bytes = await grading_file.read()

    print(f"[analyze] quiz_file={quiz_file.filename} ({len(quiz_bytes)} bytes), grading_file={grading_file.filename} ({len(grading_bytes)} bytes)")

    def error_page(msg: str) -> HTMLResponse:
        return HTMLResponse(PAGE_HEAD + f"<h1>⚠️ 오류</h1><p>{esc(msg)}</p>" + '<a class="btn" href="/">← 돌아가기</a>' + PAGE_TAIL)

    if not quiz_bytes:
        return error_page(f"퍼즈 파일('{quiz_file.filename}')이 빈 파일로 업로드되었습니다. 파일을 다시 선택해 업로드해주세요.")
    if not grading_bytes:
        return error_page(f"채점 결과 CSV 파일('{grading_file.filename}')이 빈 파일로 업로드되었습니다. 파일 선택을 다시 확인해주세요 (되돌리기/재선택 후 재업로드 권장).")

    quiz_text = quiz_bytes.decode("utf-8-sig", errors="replace")
    questions = parse_aiken(quiz_text)

    if not questions:
        return error_page("Aiken 포맷 문제를 파싱하지 못했습니다. 파일 형식을 확인해주세요.")

    try:
        parsed = parse_grading_csv(grading_bytes)
    except ValueError as e:
        return error_page(f"CSV 파일을 읽는 중 오류: {e}")

    if not parsed.rows:
        return error_page("CSV에 헤더만 있고 학생 데이터 행이 없습니다.")

    try:
        question_stats, student_stats = analyze(questions, parsed)
        summary = generate_summary(question_stats, student_stats)
    except Exception as e:
        return error_page(f"분석 중 예기치 않은 오류가 발생했습니다: {e}")

    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = {
        "created": datetime.utcnow().isoformat(),
        "questions": questions,
        "question_stats": question_stats,
        "student_stats": student_stats,
        "summary": summary,
    }

    return HTMLResponse(render_results(job_id, question_stats, student_stats, len(parsed.rows), summary))


def render_results(job_id: str, qs: list[QuestionStat], ss: list[StudentStat], n_students: int, summary: dict) -> str:
    avg_acc = round(sum(s.accuracy for s in ss) / len(ss), 1) if ss else 0.0

    q_rows = []
    for q in qs:
        dist = ", ".join(f"{k}:{v}" for k, v in q.option_dist.items()) if q.option_dist else "-"
        q_rows.append(
            f"<tr><td>{q.number}</td><td>{esc(q.text[:60])}{'…' if len(q.text) > 60 else ''}</td>"
            f"<td>{esc(q.answer)}</td><td>{q.total_answered}</td>"
            f"<td class='{acc_class(q.accuracy)}'>{q.accuracy}%</td>"
            f"<td class='small'>{esc(dist)}</td></tr>"
        )

    s_rows = []
    for s in sorted(ss, key=lambda x: x.accuracy):
        wrong = ", ".join(str(n) for n in s.wrong_question_numbers) or "-"
        s_rows.append(
            f"<tr><td>{esc(s.student_id)}</td><td>{s.correct}/{s.total}</td>"
            f"<td class='{acc_class(s.accuracy)}'>{s.accuracy}%</td>"
            f"<td class='small'>{esc(wrong)}</td></tr>"
        )

    hardest = sorted(qs, key=lambda q: q.accuracy)[:5]
    hardest_list = "".join(f"<li>문제 {q.number} ({q.accuracy}% 정답) — {esc(q.text[:50])}</li>" for q in hardest)

    body = f"""
    <h1>📊 분석 결과 <span class="badge">문제 {len(qs)}개</span>
    <span class="badge">학생 {n_students}명</span>
    <span class="badge">평균 정답률 {avg_acc}%</span></h1>

    <p><a class="btn" href="/report/{job_id}.csv">📥 전체 리포트 CSV 다운로드</a>
    <a class="btn" href="/">← 새로 분석</a></p>

    <h2>📝 요약</h2>
    <div style="background:#f4f4ff;border:1px solid #ddd;border-radius:8px;padding:14px 18px;line-height:1.7">
    <p><strong>학생별</strong> — {esc(summary['student_summary'])}</p>
    <p><strong>문항별</strong> — {esc(summary['question_summary'])}</p>
    </div>

    <h2>🔥 가장 어려웠던 문제 TOP 5</h2>
    <ul>{hardest_list}</ul>

    <h2>문제별 분석</h2>
    <table>
    <tr><th>번호</th><th>문제</th><th>정답</th><th>응답수</th><th>정답률</th><th>선택 분포</th></tr>
    {''.join(q_rows)}
    </table>

    <h2>학생별 분석 (정답률 낮은 순)</h2>
    <table>
    <tr><th>학생</th><th>점수</th><th>정답률</th><th>오답 문제번호</th></tr>
    {''.join(s_rows)}
    </table>
    """
    return PAGE_HEAD + body + PAGE_TAIL


@app.get("/report/{job_id}.csv")
def download_report(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        return JSONResponse({"error": "job not found"}, status_code=404)

    buf = io.StringIO()
    writer = csv.writer(buf)

    summary = job.get("summary")
    if summary:
        writer.writerow(["=== 요약 ==="])
        writer.writerow(["학생별", summary["student_summary"]])
        writer.writerow(["문항별", summary["question_summary"]])
        writer.writerow([])

    writer.writerow(["=== 문제별 분석 ==="])
    writer.writerow(["번호", "문제", "정답", "응답수", "정답수", "오답수", "정답률(%)"])
    for q in job["question_stats"]:
        writer.writerow([q.number, q.text, q.answer, q.total_answered, q.correct_count, q.incorrect_count, q.accuracy])

    writer.writerow([])
    writer.writerow(["=== 학생별 분석 ==="])
    writer.writerow(["학생", "정답수", "총문항", "정답률(%)", "오답 문제번호"])
    for s in job["student_stats"]:
        writer.writerow([s.student_id, s.correct, s.total, s.accuracy, " ".join(map(str, s.wrong_question_numbers))])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=quiz_report_{job_id}.csv"},
    )
