"""학생용 풀이·해설과 후속 질문 (멀티턴)."""
from core.llm import chat_json, chat_text
from core.mathtext import MATH_RULE

CIRCLED = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧"]

SOLVE_SYSTEM = """너는 친절한 고등학교 과목 튜터다. 주어진 문제를 정확히 풀고 학생 눈높이로 설명한다.
먼저 속으로 끝까지 풀고 검산한 뒤, 확정된 풀이만 적는다.
규칙:
- steps에는 정답에 이르는 과정만 3~6단계로 짧게 적고, 마지막 단계에는 계산한 최종 값을 쓴다. 앞에 번호를 붙이지 않는다.
- 시행착오, 계산을 고쳐 가는 과정, "다시 계산", "아니오", "하지만 잘못" 같은 말은 절대 쓰지 않는다.
- explanation에는 핵심 개념과 다른 보기가 틀린 이유를 2~3문장으로 적는다.
- 객관식이면 answer에 정답 보기 번호(정수), 서술형이면 모범 답안 문장을 넣는다.
- 확신이 낮으면 confidence를 "low"로 한다.
- """ + MATH_RULE + r"""
출력 JSON (LaTeX의 역슬래시는 JSON 규칙대로 두 번 쓴다):
{"steps": ["거리가 최소일 때 접선의 기울기는 $-2$이다.", "최솟값은 $\\sqrt{5}$이다."], "explanation": "설명", "answer": 2, "confidence": "high"}"""

FOLLOWUP_SYSTEM = """너는 친절한 튜터다. 학생이 방금 본 문제와 풀이에 대해 이어서 질문한다.
- "힌트만": 정답을 말하지 말고 다음 단계로 생각할 실마리만 준다.
- "더 쉽게": 중학생도 이해할 수 있는 말과 비유로 다시 설명한다.
- "예시 더": 같은 개념을 쓰는 다른 예시를 1~2개 든다.
답은 5문장 이내로 짧게 한다.
- """ + MATH_RULE


def problem_text(p: dict) -> str:
    parts = [f"{p.get('no', '')}. {p.get('question', '')}".strip()]
    if p.get("passage"):
        parts.append(f"[제시문] {p['passage']}")
    for i, c in enumerate(p.get("choices", [])):
        parts.append(f"{CIRCLED[i] if i < len(CIRCLED) else i + 1} {c}")
    return "\n".join(parts)


def solve(problem: dict) -> dict:
    res = chat_json(SOLVE_SYSTEM, problem_text(problem), temperature=0.1, think=True)
    res.setdefault("steps", [])
    res.setdefault("explanation", "")
    return res


def answer_label(problem: dict, solution: dict) -> str:
    ans = solution.get("answer")
    if problem.get("choices"):
        try:
            n = int(ans)
            return CIRCLED[n - 1] if 1 <= n <= len(CIRCLED) else str(ans)
        except (TypeError, ValueError):
            return str(ans)
    return str(ans)


def followup(problem: dict, solution: dict, history: list[dict], message: str) -> str:
    messages = [
        {"role": "system", "content": FOLLOWUP_SYSTEM},
        {"role": "user", "content": f"[문제]\n{problem_text(problem)}"},
        {"role": "assistant", "content": f"정답: {answer_label(problem, solution)}\n"
                                         + "\n".join(solution.get("steps", [])) + f"\n{solution.get('explanation', '')}"},
    ]
    messages += history[-10:]                     # 대화 기록 누적 (최근 10개)
    messages.append({"role": "user", "content": message})
    return chat_text(messages)


def narration(problem: dict, solution: dict) -> str:
    return (f"정답은 {answer_label(problem, solution)}입니다. "
            + " ".join(solution.get("steps", [])) + " " + solution.get("explanation", ""))
