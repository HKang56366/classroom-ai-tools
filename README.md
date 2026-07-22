# Classroom AI Tools

오늘 만든 두 개의 교육용 웹앱입니다. 각각 FastAPI 기반이며 VM/로컬 어디서든 실행 가능합니다.

## 1. quiz-analyzer/ — 퀴즈 채점 분석기
Aiken 포맷 퀴즈 + 학생 채점 결과 CSV를 업로드하면 문제별/학생별 통계와 자연어 요약을 생성합니다.

```bash
cd quiz-analyzer
python3 -m venv .venv && source .venv/bin/activate
pip install -r app/requirements.txt
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 2. ai-similarity-checker/ — AI 유사도 검사기
학생 제출 과제(hwpx/docx/pdf/txt)와 AI(Claude/GPT/Gemini/Grok) 참고 답안 간의 텍스트 유사도를 TF-IDF 코사인 + n-gram 자카드 + 시퀀스 유사도로 비교 분석합니다.

```bash
cd ai-similarity-checker
python3 -m venv .venv && source .venv/bin/activate
pip install -r app/requirements.txt
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

두 앱 모두 `http://127.0.0.1:8000` 접속 후 웹 UI에서 파일을 업로드해 사용합니다.
