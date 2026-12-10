"""수업 자료 전처리·색인·검색 (Ch04, Ch11, Ch12).

교사 계정마다 Chroma 컬렉션을 따로 만들어 다른 계정의 자료가 검색되지 않게 한다.
"""
import io
import re

import chromadb
from pypdf import PdfReader

from core.config import CHROMA_DIR
from core.llm import embed

_chroma = None


def _client():
    global _chroma
    if _chroma is None:
        _chroma = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return _chroma


def collection(user_id: int):
    return _client().get_or_create_collection(f"teacher_{user_id}", metadata={"hnsw:space": "cosine"})


def extract_text(data: bytes, filename: str) -> str:
    if filename.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[p.{i}]\n{text}")
        return "\n\n".join(pages)
    for enc in ("utf-8", "cp949", "euc-kr"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def split_chunks(text: str, size: int = 700, overlap: int = 120) -> list[str]:
    """문단 경계를 살려 size 글자 안팎으로 자르고, 앞뒤를 overlap 만큼 겹친다."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, buf = [], ""
    for p in paras:
        while len(p) > size:                      # 너무 긴 문단은 강제로 자른다
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.append(p[:size])
            p = p[size - overlap:]
        if len(buf) + len(p) + 1 <= size:
            buf = f"{buf}\n{p}" if buf else p
        else:
            if buf:
                chunks.append(buf)
            tail = buf[-overlap:] if buf else ""
            buf = f"{tail}\n{p}" if tail else p
    if buf:
        chunks.append(buf)
    return chunks


def index_material(user_id: int, material_id: int, filename: str, text: str) -> int:
    chunks = split_chunks(text)
    if not chunks:
        return 0
    vectors = embed(chunks)
    collection(user_id).add(
        ids=[f"m{material_id}-c{i}" for i in range(len(chunks))],
        documents=chunks,
        embeddings=vectors,
        metadatas=[{"source": filename, "material_id": material_id, "chunk": i} for i in range(len(chunks))],
    )
    return len(chunks)


def delete_material(user_id: int, material_id: int):
    """자료의 청크를 색인에서 지운다. 지운 자료는 더 이상 출제 근거로 검색되지 않는다."""
    collection(user_id).delete(where={"material_id": material_id})


def search(user_id: int, query: str, k: int = 10) -> list[dict]:
    col = collection(user_id)
    total = col.count()
    if total == 0:
        return []
    res = col.query(query_embeddings=embed([query]), n_results=min(k, total))
    return [
        {"id": cid, "text": doc, "source": meta.get("source", ""), "chunk": meta.get("chunk", 0)}
        for cid, doc, meta in zip(res["ids"][0], res["documents"][0], res["metadatas"][0])
    ]
