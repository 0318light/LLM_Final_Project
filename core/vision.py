"""학생 사진 판독: 1차 OpenCV 품질 검사 → 2차 비전 모델 판독·문제 인식."""
import cv2
import numpy as np

from core.config import BLUR_MIN, MIN_SIDE, VISION_MODEL
from core.llm import chat_json
from core.mathtext import MATH_RULE


def _decode(data: bytes):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("이미지를 열 수 없습니다.")
    return img


def quality_check(data: bytes) -> dict:
    """흐림 정도(라플라시안 분산)와 해상도를 검사한다. 모델 호출 전에 걸러 비용을 줄인다."""
    try:
        img = _decode(data)
    except ValueError as e:
        return {"ok": False, "stage": 1, "reason": str(e), "sharpness": 0, "size": (0, 0)}
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    scale = 1200 / max(h, w)                       # 크기에 따라 값이 달라지지 않게 맞춘다
    if scale < 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if min(h, w) < MIN_SIDE:
        return {"ok": False, "stage": 1, "sharpness": round(sharp),
                "size": (w, h), "reason": f"해상도가 낮아요 ({w}×{h}, 짧은 변 {MIN_SIDE}px 이상 필요)"}
    if sharp < BLUR_MIN:
        return {"ok": False, "stage": 1, "sharpness": round(sharp),
                "size": (w, h), "reason": f"사진이 흐려요 (선명도 {round(sharp)} / 기준 {int(BLUR_MIN)})"}
    return {"ok": True, "stage": 1, "sharpness": round(sharp), "size": (w, h), "reason": ""}


def to_jpeg(data: bytes, max_side: int = 2000) -> bytes:
    img = _decode(data)
    h, w = img.shape[:2]
    if max(h, w) > max_side:
        s = max_side / max(h, w)
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return buf.tobytes()


READ_SYSTEM = """너는 시험지 사진 판독기다. 사진 속 문제를 원문 그대로 옮긴다.
규칙:
- 글자를 고치거나 요약하거나 풀이하지 않는다. 맞춤법이 틀려도 보이는 그대로 적는다.
- 페이지 일부가 잘렸거나, 흐리거나, 빛 반사·그림자로 어떤 문제의 글자를 확실히 읽을 수 없으면 readable을 false로 하고
  reason에 어느 문제의 어느 부분이 문제인지 학생이 이해할 수 있게 한 문장으로 적는다.
- 문제지가 아닌 사진이면 readable false, reason "문제지 사진이 아니에요".
- 보기 번호(①, 1) 등)는 choices에서 떼고 내용만 적는다. 보기가 없으면 빈 배열.
- 그림·그래프는 passage에 [그림: 간단한 설명]으로 적는다.
- """ + MATH_RULE + """
출력 JSON (LaTeX의 역슬래시는 JSON 규칙대로 두 번 쓴다):
{"readable": true, "reason": "", "problems": [{"no": "1", "question": "발문", "passage": "제시문(없으면 빈 문자열)", "choices": ["보기1", "보기2"]}]}"""


def read_page(data: bytes) -> dict:
    res = chat_json(READ_SYSTEM, "이 문제지 페이지를 판독해 주세요.", model=VISION_MODEL,
                    temperature=0, images=[to_jpeg(data)])
    readable = bool(res.get("readable"))
    problems = res.get("problems") or []
    if readable and not problems:
        readable, res["reason"] = False, "사진에서 문제를 찾지 못했어요."
    return {"ok": readable, "stage": 2, "reason": res.get("reason", ""), "problems": problems if readable else []}


def check_page(data: bytes) -> dict:
    q = quality_check(data)
    if not q["ok"]:
        return {**q, "problems": []}
    r = read_page(data)
    return {**r, "sharpness": q["sharpness"], "size": q["size"]}
