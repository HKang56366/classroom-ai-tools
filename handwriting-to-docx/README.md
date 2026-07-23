# 손글씨 → Word 변환기 (로컬 실행 가이드)

학생이 jpeg/png/pdf로 제출한 손글씨 과제를 Vertex AI Gemini로 읽어 편집 가능한 .docx로 변환하는 앱입니다.

## 1. 사전 준비물

- Python 3.9 이상
- **poppler-utils** (pdftoppm 명령 포함) — PDF를 페이지 이미지로 변환하는 데 필요
  - Windows: https://github.com/oschwartz10612/poppler-windows/releases 다운로드 후 PATH 등록
  - Mac: `brew install poppler`
  - Linux: `sudo apt install poppler-utils`
- **GCP 서비스 계정 키 (JSON)** — Vertex AI API가 활성화된 프로젝트의 키 필요
  - GCP 콘솔 → API 및 서비스 → 라이브러리 → "Vertex AI API" 활성화
  - IAM → 서비스 계정 → 키 생성 (JSON) 후 다운로드

## 2. 압축 해제 후 환경변수 설정

```bash
cd handwriting-to-docx
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt

export GOOGLE_APPLICATION_CREDENTIALS="/path/to/your-service-account-key.json"
export GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
```

Windows PowerShell:
```powershell
$env:GOOGLE_APPLICATION_CREDENTIALS="C:\path\to\your-service-account-key.json"
$env:GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
```

## 3. 실행

```bash
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

브라우저에서 `http://127.0.0.1:8000` 접속 → jpeg/png/pdf 업로드 → 변환.

`samples/` 폴더의 예시 파일로 먼저 테스트해볼 수 있습니다.

## 참고

- OCR은 Vertex AI Gemini 2.5 Flash를 사용하며, 손글씨/IPA 음성기호도 인식하지만 100% 정확하지 않을 수 있습니다.
- 나무 구조도 같은 그림/도표는 텍스트로 옮기지 못하고 `[그림: ...설명...]`으로 대체 표기됩니다.
- 변환된 문서는 반드시 원본과 대조하여 검토 후 사용하세요.
