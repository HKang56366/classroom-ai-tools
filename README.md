# Classroom AI Tools

오늘 만든 세 개의 교육용 웹앱입니다. 각각 FastAPI 기반이며 VM/로컬 어디서든 실행 가능합니다.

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

## 3. handwriting-to-docx/ — 손글씨 → Word 변환기
학생이 jpeg/png/pdf로 제출한 손글씨 과제를 Vertex AI Gemini로 읽어 편집 가능한 .docx로 변환합니다.
IPA 음성기호 등 특수 기호도 인식 가능하며, GCP 서비스 계정(Vertex AI API 활성화 필요)이 있어야 동작합니다.
자세한 설정은 `handwriting-to-docx/README.md` 참고.

```bash
cd handwriting-to-docx
python3 -m venv .venv && source .venv/bin/activate
pip install -r app/requirements.txt
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/key.json"
export GOOGLE_CLOUD_PROJECT="your-project-id"
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

모든 앱은 실행 후 `http://127.0.0.1:8000` 접속 → 웹 UI에서 파일 업로드로 사용합니다.
