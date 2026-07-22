"""학생 채점 결과 CSV 자동 감지 + 분석 로직."""
from __future__ import annotations

import io
import csv
import re
from dataclasses import dataclass, field

from .aiken import Question

META_HEADER_HINTS = [
    "id", "학번", "번호", "no", "num", "name", "이름", "성명", "student", "학생",
]

CORRECT_TOKENS = {
    "1", "true", "t", "y", "yes", "o", "correct", "정답", "맞음", "맞다", "참",
}
INCORRECT_TOKENS = {
    "0", "false", "f", "n", "no", "x", "incorrect", "오답", "틀림", "틀리다", "거짓",
}


def _norm(v: str) -> str:
    return (v or "").strip().lower()


def _is_meta_header(header: str) -> bool:
    h = header.strip().lower()
    return any(hint in h for hint in META_HEADER_HINTS)


def _looks_like_correctness(values: set[str]) -> bool:
    if not values:
        return False
    return values.issubset(CORRECT_TOKENS | INCORRECT_TOKENS)


def _looks_like_choice(values: set[str], valid_letters: set[str]) -> bool:
    if not values:
        return False
    letters_ok = values.issubset({v.lower() for v in valid_letters})
    numeric_ok = all(re.fullmatch(r"[1-9][0-9]?", v) for v in values)
    return letters_ok or numeric_ok


@dataclass
class ParsedGrading:
    student_meta_headers: list[str]
    question_headers: list[str]
    rows: list[dict]
    column_kind: dict[str, str] = field(default_factory=dict)


def parse_grading_csv(content: bytes) -> ParsedGrading:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        raise ValueError("CSV가 비어 있습니다.")

    header = [h.strip() for h in rows[0]]
    data_rows = [r for r in rows[1:] if any(c.strip() for c in r)]

    meta_headers = [h for h in header if _is_meta_header(h)]
    if not meta_headers:
        meta_headers = [header[0]]
    question_headers = [h for h in header if h not in meta_headers]

    dict_rows = []
    for r in data_rows:
        row = {}
        for i, h in enumerate(header):
            row[h] = r[i].strip() if i < len(r) else ""
        dict_rows.append(row)

    return ParsedGrading(
        student_meta_headers=meta_headers,
        question_headers=question_headers,
        rows=dict_rows,
    )


def detect_column_kinds(parsed: ParsedGrading, questions: list[Question]) -> None:
    valid_letters: set[str] = set()
    for q in questions:
        valid_letters |= set(q.option_letters)

    for h in parsed.question_headers:
        values = {_norm(row.get(h, "")) for row in parsed.rows if row.get(h, "").strip()}
        if _looks_like_correctness(values):
            parsed.column_kind[h] = "correctness"
        elif _looks_like_choice(values, valid_letters):
            parsed.column_kind[h] = "choice"
        else:
            parsed.column_kind[h] = "choice"


def _choice_to_letter(raw: str, q: Question) -> str:
    raw = raw.strip()
    if not raw:
        return ""
    up = raw.upper()
    if up in q.options:
        return up
    if re.fullmatch(r"[1-9][0-9]?", raw):
        idx = int(raw) - 1
        letters = q.option_letters
        if 0 <= idx < len(letters):
            return letters[idx]
    return up


def is_correct(raw: str, header: str, q: Question, kind: str) -> bool | None:
    v = _norm(raw)
    if not v:
        return None
    if kind == "correctness":
        if v in CORRECT_TOKENS:
            return True
        if v in INCORRECT_TOKENS:
            return False
        return None
    letter = _choice_to_letter(raw, q)
    if not letter:
        return None
    return letter == q.answer


@dataclass
class QuestionStat:
    number: int
    text: str
    answer: str
    total_answered: int
    correct_count: int
    incorrect_count: int
    accuracy: float
    option_dist: dict[str, int] = field(default_factory=dict)


@dataclass
class StudentStat:
    student_id: str
    total: int
    correct: int
    incorrect: int
    accuracy: float
    wrong_question_numbers: list[int]


def analyze(
    questions: list[Question], parsed: ParsedGrading
) -> tuple[list[QuestionStat], list[StudentStat]]:
    detect_column_kinds(parsed, questions)

    n = min(len(questions), len(parsed.question_headers))
    q_to_header = {questions[i].number: parsed.question_headers[i] for i in range(n)}

    question_stats: list[QuestionStat] = []
    student_stats: list[StudentStat] = []

    for q in questions[:n]:
        header = q_to_header[q.number]
        kind = parsed.column_kind.get(header, "choice")
        total = correct = incorrect = 0
        option_dist: dict[str, int] = {letter: 0 for letter in q.option_letters}

        for row in parsed.rows:
            raw = row.get(header, "")
            result = is_correct(raw, header, q, kind)
            if kind == "choice":
                letter = _choice_to_letter(raw, q)
                if letter in option_dist:
                    option_dist[letter] += 1
            if result is None:
                continue
            total += 1
            if result:
                correct += 1
            else:
                incorrect += 1

        acc = (correct / total * 100) if total else 0.0
        question_stats.append(
            QuestionStat(
                number=q.number,
                text=q.text,
                answer=q.answer,
                total_answered=total,
                correct_count=correct,
                incorrect_count=incorrect,
                accuracy=round(acc, 1),
                option_dist=option_dist,
            )
        )

    id_header = parsed.student_meta_headers[0] if parsed.student_meta_headers else None
    for i, row in enumerate(parsed.rows):
        if id_header:
            sid = " ".join(row.get(h, "") for h in parsed.student_meta_headers if row.get(h))
            sid = sid.strip() or f"학생{i + 1}"
        else:
            sid = f"학생{i + 1}"

        total = correct = incorrect = 0
        wrong_numbers: list[int] = []
        for q in questions[:n]:
            header = q_to_header[q.number]
            kind = parsed.column_kind.get(header, "choice")
            raw = row.get(header, "")
            result = is_correct(raw, header, q, kind)
            if result is None:
                continue
            total += 1
            if result:
                correct += 1
            else:
                incorrect += 1
                wrong_numbers.append(q.number)

        acc = (correct / total * 100) if total else 0.0
        student_stats.append(
            StudentStat(
                student_id=sid,
                total=total,
                correct=correct,
                incorrect=incorrect,
                accuracy=round(acc, 1),
                wrong_question_numbers=wrong_numbers,
            )
        )

    return question_stats, student_stats
