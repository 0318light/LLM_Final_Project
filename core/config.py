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

# 모델
CHAT_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4o")
EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
TTS_MODEL = os.getenv("OPENAI_TTS_MODEL", "tts-1")
TTS_VOICE = os.getenv("OPENAI_TTS_VOICE", "alloy")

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
