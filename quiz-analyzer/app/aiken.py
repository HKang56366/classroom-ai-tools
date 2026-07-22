"""Aiken 포맷 퀴즈 파서.

Aiken 형식 예시:

What is 2+2?
A) 3
B) 4
C) 5
D) 6
ANSWER: B

여러 문제가 빈 줄로 구분되어 반복됩니다.
옵션 표기는 "A)" "A." "A:" 등 다양한 변형을 허용합니다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


OPTION_RE = re.compile(r"^\s*([A-Za-z])[\)\.\:]\s*(.+)$")
ANSWER_RE = re.compile(r"^\s*ANSWER\s*[:\.]?\s*([A-Za-z])\s*$", re.IGNORECASE)


@dataclass
class Question:
    number: int
    text: str
    options: dict[str, str] = field(default_factory=dict)  # {"A": "3", ...}
    answer: str = ""  # 정답 letter (대문자)

    @property
    def option_letters(self) -> list[str]:
        return list(self.options.keys())


def parse_aiken(content: str) -> list[Question]:
    """Aiken 텍스트를 파싱해 Question 리스트를 반환합니다."""
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    questions: list[Question] = []
    cur_text_lines: list[str] = []
    cur_options: dict[str, str] = {}
    cur_answer = ""
    q_num = 0

    def flush():
        nonlocal cur_text_lines, cur_options, cur_answer, q_num
        text = " ".join(t.strip() for t in cur_text_lines if t.strip()).strip()
        if text and cur_options:
            q_num += 1
            questions.append(
                Question(
                    number=q_num,
                    text=text,
                    options=dict(cur_options),
                    answer=cur_answer.upper(),
                )
            )
        cur_text_lines = []
        cur_options = {}
        cur_answer = ""

    for raw_line in lines:
        line = raw_line.rstrip()

        if not line.strip():
            continue

        m_ans = ANSWER_RE.match(line)
        if m_ans:
            cur_answer = m_ans.group(1)
            flush()
            continue

        m_opt = OPTION_RE.match(line)
        if m_opt:
            letter = m_opt.group(1).upper()
            cur_options[letter] = m_opt.group(2).strip()
            continue

        if cur_options:
            flush()
        cur_text_lines.append(line)

    flush()
    return questions


def questions_to_dict(questions: list[Question]) -> list[dict]:
    return [
        {
            "number": q.number,
            "text": q.text,
            "options": q.options,
            "answer": q.answer,
        }
        for q in questions
    ]
