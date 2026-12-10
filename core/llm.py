"""OpenAI·Gemini 호출 공통 함수 (Ch03). JSON 출력, 이미지 입력, 임베딩, TTS."""
import base64
import io
import json
import re
import threading
import time
import wave
from collections import defaultdict, deque

import httpx
from openai import OpenAI

from core import mathtext
from core.config import (API_KEY, API_RETRIES, BASE_URL, CHAT_MODEL, EMBED_MODEL, GEMINI_RPM, TTS_MODEL, TTS_VOICE,
                         USE_GEMINI)

_client = None
_lock = threading.Lock()
_sent = defaultdict(deque)                             # 모델별 최근 1분간 호출 시각


def _throttle(request: httpx.Request):
    """Gemini 무료 등급의 분당 호출 한도를 넘지 않도록 채팅 호출 전에 기다린다."""
    if not request.url.path.endswith("/chat/completions"):
        return
    times = _sent[json.loads(request.content).get("model")]
    while True:
        with _lock:
            now = time.monotonic()
            while times and now - times[0] >= 60:
                times.popleft()
            if len(times) < GEMINI_RPM:
                times.append(now)
                return
            wait = 60 - (now - times[0])
        time.sleep(wait + 0.1)


def _wait_on_limit(response: httpx.Response):
    """그래도 분당 한도(429)에 걸리면 서버가 알려 준 시간만큼 쉰다. 다시 보내는 것은 OpenAI 클라이언트가 한다."""
    if response.status_code != 429:
        return
    body = response.read().decode("utf-8", "ignore")
    m = re.search(r"retry in ([\d.]+)s", body)
    if m and float(m[1]) <= 60 and "PerDay" not in body:
        time.sleep(float(m[1]) + 0.5)


# 출제 체인(LangChain)도 이 클라이언트를 함께 써야 호출 수가 합쳐서 계산된다.
http_client = httpx.Client(timeout=120, event_hooks={"request": [_throttle], "response": [_wait_on_limit]}) \
    if USE_GEMINI else None


def client() -> OpenAI:
    global _client
    if _client is None:
        if not API_KEY:
            raise RuntimeError("API 키가 없습니다. .env 파일에 키를 넣어 주세요.")
        _client = OpenAI(api_key=API_KEY, base_url=BASE_URL, max_retries=API_RETRIES, http_client=http_client)
    return _client


def chat_json(system: str, user: str, model: str = CHAT_MODEL, temperature: float = 0.2,
              images: list[bytes] | None = None, think: bool = False) -> dict:
    """system 역할을 주고 JSON 객체로만 답을 받는다 (Ch04)."""
    if images:
        content = [{"type": "text", "text": user}]
        for img in images:
            b64 = base64.b64encode(img).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}})
    else:
        content = user
    extra = {"reasoning_effort": "medium"} if think and USE_GEMINI else {}   # 답하기 전에 속으로 풀어 보게 한다
    resp = client().chat.completions.create(
        model=model,
        temperature=temperature,
        **extra,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": content}],
    )
    return mathtext.loads(resp.choices[0].message.content)


def chat_text(messages: list[dict], model: str = CHAT_MODEL, temperature: float = 0.4) -> str:
    """대화 기록(messages)을 그대로 넘기는 멀티턴 호출 (Ch04, Ch09)."""
    resp = client().chat.completions.create(model=model, temperature=temperature, messages=messages)
    return resp.choices[0].message.content


def embed(texts: list[str]) -> list[list[float]]:
    out = []
    for i in range(0, len(texts), 100):
        resp = client().embeddings.create(model=EMBED_MODEL, input=texts[i:i + 100])
        out.extend(d.embedding for d in resp.data)
    return out


def tts(text: str) -> bytes:
    """해설을 음성으로 변환 (Ch05). OpenAI는 mp3, Gemini는 wav를 돌려준다."""
    if USE_GEMINI:
        return _gemini_tts(text[:4000])
    resp = client().audio.speech.create(model=TTS_MODEL, voice=TTS_VOICE, input=text[:4000])
    return resp.content


def _gemini_tts(text: str) -> bytes:
    """Gemini 음성은 OpenAI 호환 주소에 없어서 자체 주소로 직접 호출한다."""
    resp = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{TTS_MODEL}:generateContent",
        headers={"x-goog-api-key": API_KEY}, timeout=120,
        json={"contents": [{"parts": [{"text": text}]}],
              "generationConfig": {
                  "responseModalities": ["AUDIO"],
                  "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": TTS_VOICE}}}}},
    )
    resp.raise_for_status()
    part = resp.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
    audio = base64.b64decode(part["data"])
    if audio[:4] == b"RIFF":
        return audio
    buf = io.BytesIO()                                 # 일부 모델은 머리말 없는 PCM(24kHz)을 주므로 wav로 감싼다
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(audio)
    return buf.getvalue()
