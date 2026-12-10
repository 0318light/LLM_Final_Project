"""출제 → 독립 풀이 검증 → 재생성 → 검토 파이프라인.

- 생성·재생성은 LangChain LCEL 체인(prompt | llm | parser)으로 구성한다 (Ch09).
- 객관식은 정답을 가린 채 별도 호출로 다시 풀게 해서 정답이 정확히 하나인지 검증한다.
- 검증에 실패한 문항만 최대 MAX_RETRY 번 다시 만든다 (Ch06).
"""
import json

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from core.config import API_KEY, API_RETRIES, BASE_URL, CHAT_MODEL, GEN_BATCH, MAX_RETRY
from core.llm import chat_json, http_client
from core import rag

ITEM_FORMAT = """{"items": [
  {"type": "mc", "question": "발문", "passage": "제시문(없으면 빈 문자열)",
   "choices": ["보기1", "보기2", "보기3", "보기4", "보기5"], "answer": 3,
   "explanation": "정답 해설", "source_chunk": "근거 청크 ID"},
  {"type": "sa", "question": "발문", "passage": "",
   "choices": [], "answer": "모범 답안", "explanation": "채점 기준과 해설", "source_chunk": "근거 청크 ID"}
]}"""

GEN_SYSTEM = """너는 {subject} 과목의 숙련된 출제 교사다.
반드시 아래 [수업 자료]에 있는 내용만 근거로 문항을 만든다. 자료에 없는 사실을 지어내지 않는다.
규칙:
- 객관식(mc)은 보기 5개, 정답은 정확히 하나. 나머지 보기는 자료에 비추어 분명히 틀려야 한다.
- 객관식 answer는 정답 보기 번호(1~5 정수)다.
- "옳지 않은 것은?" 유형도 정답(옳지 않은 보기)은 하나만 있어야 한다.
- 보기 앞에 ①, 1. 같은 번호를 붙이지 않는다.
- source_chunk에는 근거로 쓴 청크 ID(예: m1-c3)를 그대로 적는다.
- 이미 만든 문항과 내용이 겹치지 않게 한다.
- 맞춤법과 띄어쓰기를 정확히 지킨다.
출력은 다음 JSON 형식만 사용한다:
{format}"""

GEN_HUMAN = """[출제 조건]
과목: {subject} / 단원 범위: {unit_range}
이번에 만들 문항: 객관식 {n_mc}개, 주관식 {n_sa}개 (객관식 먼저)

[이미 만든 문항 발문]
{previous}

[수업 자료]
{context}"""

REGEN_HUMAN = """아래 문항이 검증에서 탈락했다. 같은 유형으로 새 문항 1개를 만들어라.
탈락 이유: {reason}
탈락한 문항: {item}

[이미 만든 문항 발문]
{previous}

[수업 자료]
{context}"""


def _llm(temperature: float):
    return ChatOpenAI(model=CHAT_MODEL, temperature=temperature, api_key=API_KEY, base_url=BASE_URL,
                      max_retries=API_RETRIES, http_client=http_client).bind(response_format={"type": "json_object"})


def build_chains():
    gen_prompt = ChatPromptTemplate.from_messages([("system", GEN_SYSTEM), ("human", GEN_HUMAN)])
    regen_prompt = ChatPromptTemplate.from_messages([("system", GEN_SYSTEM), ("human", REGEN_HUMAN)])
    parser = JsonOutputParser()
    return gen_prompt | _llm(0.7) | parser, regen_prompt | _llm(0.8) | parser


def format_context(chunks: list[dict]) -> str:
    return "\n\n".join(f"[{c['id']}] ({c['source']})\n{c['text']}" for c in chunks)


def _clean_item(it: dict, kind: str) -> dict:
    it = dict(it)
    it["type"] = kind
    it.setdefault("passage", "")
    it.setdefault("explanation", "")
    it.setdefault("source_chunk", "")
    if kind == "mc":
        it["choices"] = [str(c).strip() for c in it.get("choices", [])][:5]
        try:
            it["answer"] = int(it.get("answer"))
        except (TypeError, ValueError):
            it["answer"] = 0
    else:
        it["choices"] = []
        it["answer"] = str(it.get("answer", ""))
    return it


# ---------- 검증 ----------
VERIFY_SYSTEM = """너는 처음 이 문제를 받은 우수한 학생이자 검토 교사다. 정답은 알려주지 않는다.
각 보기가 발문의 조건에 맞는 정답인지 하나씩 판단하라.
정답이 될 수 있는 보기 번호를 모두 찾아라. 하나도 없으면 빈 배열이다.
출력 JSON: {"correct_choices": [번호...], "reason": "판단 근거 한두 문장"}"""


def verify_mc(item: dict, context: str) -> dict:
    """정답을 가린 문항을 독립적으로 다시 풀어서 단일 정답인지 확인한다."""
    if len(item.get("choices", [])) != 5 or item.get("answer") not in range(1, 6):
        return {"ok": False, "reason": "보기가 5개가 아니거나 정답 번호가 잘못되었습니다.", "found": []}
    choices = "\n".join(f"{i}. {c}" for i, c in enumerate(item["choices"], start=1))
    user = (f"[참고 자료]\n{context}\n\n[문제]\n{item['question']}\n"
            f"{('[제시문] ' + item['passage']) if item.get('passage') else ''}\n{choices}")
    res = chat_json(VERIFY_SYSTEM, user, temperature=0)
    found = sorted({int(x) for x in res.get("correct_choices", []) if str(x).isdigit()})
    if found == [item["answer"]]:
        return {"ok": True, "reason": "", "found": found}
    if not found:
        reason = "독립 풀이에서 정답이 없다고 판단했습니다."
    elif len(found) > 1:
        reason = f"독립 풀이에서 {', '.join(map(str, found))}번이 모두 정답으로 판단되었습니다."
    else:
        reason = f"생성된 정답은 {item['answer']}번인데 독립 풀이는 {found[0]}번을 골랐습니다."
    return {"ok": False, "reason": f"{reason} ({res.get('reason', '')})", "found": found}


# ---------- 검토 ----------
REVIEW_SYSTEM = """너는 문제지 최종 검토 교사다. 각 문항을 [수업 자료]와 대조해 검토하라.
- typo_fixes: 문항·보기·정답의 오타나 맞춤법 오류. 원문에 실제로 있는 문자열만 before에 쓴다.
- relevance: 근거 청크 내용과 관련 있으면 "ok", 약하면 "weak"
- appropriate: 발문과 정답이 적절하면 true
- comment: 고칠 점이 있으면 한 문장, 없으면 빈 문자열
출력 JSON: {"reviews": [{"no": 1, "typo_fixes": [{"before": "", "after": ""}], "relevance": "ok", "appropriate": true, "comment": ""}]}"""


def review_items(items: list[dict], context: str) -> list[dict]:
    payload = [{"no": i + 1, **{k: it[k] for k in ("type", "question", "passage", "choices", "answer", "source_chunk")}}
               for i, it in enumerate(items)]
    res = chat_json(REVIEW_SYSTEM, f"[수업 자료]\n{context}\n\n[문항]\n{json.dumps(payload, ensure_ascii=False)}")
    by_no = {r.get("no"): r for r in res.get("reviews", [])}
    return [by_no.get(i + 1, {}) for i in range(len(items))]


def _apply_fix(item: dict, before: str, after: str) -> bool:
    if not before or before == after:
        return False
    hit = False
    for key in ("question", "passage", "explanation"):
        if before in item.get(key, ""):
            item[key] = item[key].replace(before, after)
            hit = True
    for i, c in enumerate(item.get("choices", [])):
        if before in c:
            item["choices"][i] = c.replace(before, after)
            hit = True
    if isinstance(item.get("answer"), str) and before in item["answer"]:
        item["answer"] = item["answer"].replace(before, after)
        hit = True
    return hit


# ---------- 전체 파이프라인 ----------
def generate_worksheet(user_id: int, subject: str, unit_range: str, n_mc: int, n_sa: int, progress=None) -> dict:
    """progress(단계 이름, 0~1 진행률) 콜백으로 화면에 진행 상황을 알린다."""
    say = progress or (lambda *_: None)

    say("수업 자료에서 단원 범위 본문 검색", 0.05)
    chunks = rag.search(user_id, f"{subject} {unit_range}", k=max(12, n_mc + n_sa))
    if not chunks:
        raise ValueError("검색된 수업 자료가 없습니다. 먼저 자료를 업로드해 주세요.")
    context = format_context(chunks)
    gen_chain, regen_chain = build_chains()

    # 1) 문항 생성 (GEN_BATCH 개씩)
    plan = ["mc"] * n_mc + ["sa"] * n_sa
    items: list[dict] = []
    for start in range(0, len(plan), GEN_BATCH):
        batch = plan[start:start + GEN_BATCH]
        say(f"문항 생성 {start + 1}~{start + len(batch)} / {len(plan)}", 0.1 + 0.4 * start / len(plan))
        res = gen_chain.invoke({
            "format": ITEM_FORMAT, "subject": subject, "unit_range": unit_range,
            "n_mc": batch.count("mc"), "n_sa": batch.count("sa"),
            "previous": "\n".join(f"- {it['question']}" for it in items) or "(없음)",
            "context": context,
        })
        got = res.get("items", [])
        mcs = [g for g in got if g.get("type") == "mc"]
        sas = [g for g in got if g.get("type") == "sa"]
        for kind in batch:                        # 요청한 유형·개수에 맞춰 채운다
            pool = mcs if kind == "mc" else sas
            if pool:
                items.append(_clean_item(pool.pop(0), kind))
            else:
                items.append(_clean_item({"question": "", "answer": ""}, kind))

    # 2) 독립 풀이 검증 + 실패 문항 재생성
    for i, it in enumerate(items):
        say(f"정답 검증 {i + 1} / {len(items)}", 0.5 + 0.3 * i / len(items))
        it["retries"] = 0
        it["regen_history"] = []
        if it["type"] != "mc" and it["question"]:
            it["verified"] = True
            continue
        check = verify_mc(it, context) if it["question"] else {"ok": False, "reason": "문항이 비어 있습니다."}
        while not check["ok"] and it["retries"] < MAX_RETRY:
            it["regen_history"].append({"question": it["question"], "reason": check["reason"]})
            res = regen_chain.invoke({
                "format": ITEM_FORMAT, "subject": subject, "reason": check["reason"],
                "item": json.dumps({k: it.get(k) for k in ("question", "passage", "choices", "answer")}, ensure_ascii=False),
                "previous": "\n".join(f"- {x['question']}" for x in items if x is not it),
                "context": context,
            })
            new = (res.get("items") or [{}])[0]
            keep = {"retries": it["retries"] + 1, "regen_history": it["regen_history"]}
            it.clear()
            it.update(_clean_item(new, plan[i]), **keep)
            check = verify_mc(it, context) if it["type"] == "mc" else {"ok": bool(it["question"]), "reason": ""}
        it["verified"] = check["ok"]
        it["verify_note"] = "" if check["ok"] else check["reason"]

    # 3) 검토 (오타·본문 연관성·적절성)
    say("오타·본문 연관성·적절성 검토", 0.85)
    reviews = review_items(items, context)
    typo_count = 0
    for it, rv in zip(items, reviews):
        fixes = []
        for f in rv.get("typo_fixes", []) or []:
            if _apply_fix(it, f.get("before", ""), f.get("after", "")):
                fixes.append(f)
        typo_count += len(fixes)
        it["review"] = {
            "typo_fixes": fixes,
            "relevance": rv.get("relevance", "ok"),
            "appropriate": rv.get("appropriate", True),
            "comment": rv.get("comment", ""),
        }

    sources = {c["id"]: f"{c['source']} 청크 #{c['chunk']}" for c in chunks}
    for n, it in enumerate(items, start=1):
        it["no"] = n
        it["source_label"] = sources.get(it.get("source_chunk"), it.get("source_chunk") or "근거 없음")

    mc_items = [x for x in items if x["type"] == "mc"]
    stats = {
        "total": len(items),
        "mc_total": len(mc_items),
        "mc_verified": sum(1 for x in mc_items if x.get("verified")),
        "regenerated": sum(1 for x in items if x.get("retries")),
        "typo_fixed": typo_count,
        "flagged": sum(1 for x in items if x["review"]["relevance"] != "ok" or not x["review"]["appropriate"]),
    }
    say("완료", 1.0)
    return {"items": items, "stats": stats}
