"""경로·모델·기준값 설정. 값은 .env 로 바꿀 수 있다."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "app.db"
CHROMA_DIR = DATA_DIR / "chroma"
PDF_DIR = DATA_DIR / "pdfs"
UPLOAD_DIR = DATA_DIR / "uploads"
for d in (DATA_DIR, CHROMA_DIR, PDF_DIR, UPLOAD_DIR):
    d.mkdir(parents=True, exist_ok=True)

# AI 서비스: GEMINI_API_KEY가 있으면 Gemini(OpenAI 호환 주소), 없으면 OpenAI를 쓴다.
USE_GEMINI = bool(os.getenv("GEMINI_API_KEY"))
if USE_GEMINI:
    API_KEY = os.getenv("GEMINI_API_KEY")
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
    CHAT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    VISION_MODEL = os.getenv("GEMINI_VISION_MODEL", "gemini-3.5-flash")
    EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
    TTS_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts")
    TTS_VOICE = os.getenv("GEMINI_TTS_VOICE", "Kore")
else:
    API_KEY = os.getenv("OPENAI_API_KEY")
    BASE_URL = os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"
    CHAT_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4o")
    EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
    TTS_MODEL = os.getenv("OPENAI_TTS_MODEL", "tts-1")
    TTS_VOICE = os.getenv("OPENAI_TTS_VOICE", "alloy")
GEMINI_RPM = int(os.getenv("GEMINI_RPM", "14"))         # 모델별 1분 호출 수 (무료 등급 한도 15보다 조금 낮게)
API_RETRIES = 6                                        # 사용량 제한·일시 오류 때 다시 시도할 횟수

# 출제
MAX_RETRY = int(os.getenv("MAX_RETRY", "2"))          # 검증 실패 문항 재생성 최대 횟수
GEN_BATCH = 5                                          # 한 번에 생성할 문항 수
TARGET_PAGES = (5, 6)                                  # A4 목표 페이지 수

# 사진 1차 검사 (OpenCV)
BLUR_MIN = float(os.getenv("BLUR_MIN", "100"))        # 라플라시안 분산 최소값
MIN_SIDE = int(os.getenv("MIN_SIDE", "800"))          # 짧은 변 최소 픽셀

# 한글 폰트 (PDF용). 비워 두면 아래 후보에서 자동으로 찾는다.
KOREAN_FONT = os.getenv("KOREAN_FONT", "")
FONT_CANDIDATES = [
    KOREAN_FONT,
    str(BASE_DIR / "fonts" / "NanumGothic.ttf"),
    "C:/Windows/Fonts/malgun.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/Library/Fonts/AppleGothic.ttf",
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
]
