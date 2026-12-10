"""OpenAI 호출 공통 함수 (Ch03). JSON 출력, 이미지 입력, 임베딩, TTS."""
import base64
import json
import os

from openai import OpenAI

from core.config import CHAT_MODEL, EMBED_MODEL, TTS_MODEL, TTS_VOICE

_client = None


def client() -> OpenAI:
    global _client
    if _client is None:
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY가 없습니다. .env 파일에 키를 넣어 주세요.")
        _client = OpenAI()
    return _client


def chat_json(system: str, user: str, model: str = CHAT_MODEL, temperature: float = 0.2,
              images: list[bytes] | None = None) -> dict:
    """system 역할을 주고 JSON 객체로만 답을 받는다 (Ch04)."""
    if images:
        content = [{"type": "text", "text": user}]
        for img in images:
            b64 = base64.b64encode(img).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}})
    else:
        content = user
    resp = client().chat.completions.create(
        model=model,
        temperature=temperature,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": content}],
    )
    return json.loads(resp.choices[0].message.content)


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
    """해설을 음성(mp3)으로 변환 (Ch05)."""
    resp = client().audio.speech.create(model=TTS_MODEL, voice=TTS_VOICE, input=text[:4000])
    return resp.content
