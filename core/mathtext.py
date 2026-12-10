"""수식(LaTeX)이 섞인 글을 안전하게 읽고 화면에 맞게 다듬는다."""
import json
import re

MATH_RULE = (
    "수식은 반드시 LaTeX로 쓰고 $ 기호로 감싼다. 예: $y^2=-8x$, $\\sqrt{5}$, $\\frac{1}{2}$. "
    "문장 속의 짧은 식과 변수도 $로 감싼다. 프로그램 코드는 $ 대신 백틱(`)으로 감싼다."
)

_COMMANDS = (
    "sqrt|frac|dfrac|tfrac|times|div|pm|mp|cdot|cdots|ldots|dots|neq|ne|leq|le|geq|ge|lt|gt|approx|equiv|infty|"
    "alpha|beta|gamma|delta|epsilon|theta|lambda|mu|nu|pi|rho|sigma|tau|phi|omega|Delta|Sigma|Omega|"
    "sin|cos|tan|log|ln|lim|sum|int|prod|to|rightarrow|Rightarrow|leftarrow|therefore|because|"
    "left|right|text|mathrm|mathbf|overline|bar|vec|hat|angle|triangle|circ|perp|parallel|binom|begin|end|"
    "in|notin|not|subset|cup|cap|emptyset|forall|exists|nabla|partial|quad|big|Big|rm"
)
_JSON_ESCAPE = re.compile(r'\\\\|\\(?:(?:' + _COMMANDS + r')(?![A-Za-z])|u[0-9a-fA-F]{4}|.)', re.S)


def loads(raw: str):
    r"""AI가 JSON 안에 \sqrt, \frac 처럼 역슬래시를 한 번만 쓴 경우도 바르게 읽는다."""
    def fix(m):
        t = m[0]
        if t == "\\\\" or len(t) == 2 and t[1] in '"\\/bfnrt' or re.fullmatch(r"\\u[0-9a-fA-F]{4}", t):
            return t
        return "\\" + t                                 # 올바른 JSON 표기(\\sqrt)로 바꾼다
    return json.loads(_JSON_ESCAPE.sub(fix, raw))


_BRACE = r"\{(?:[^{}]|\{[^{}]*\})*\}"
_KEEP = re.compile(r"(`[^`]*`|\$\$.+?\$\$|\$[^$\n]+\$)", re.S)
_BARE = re.compile(
    rf"\\(?:{_COMMANDS})(?![A-Za-z])(?:{_BRACE})*|[A-Za-z0-9]+\^(?:{_BRACE}|-?[A-Za-z0-9]+)|\b[A-Za-z]_(?:{_BRACE}|\d+\b)")


def to_markdown(text) -> str:
    """st.markdown으로 보여 줄 글. $로 감싸지 않은 수식(예전 기록 포함)도 찾아서 수식으로 바꾼다."""
    text = re.sub(r"\\\((.+?)\\\)", lambda m: f"${m[1].strip()}$", str(text), flags=re.S)
    text = re.sub(r"\\\[(.+?)\\\]", lambda m: f"$${m[1].strip()}$$", text, flags=re.S)
    parts = _KEEP.split(text)
    for i in range(0, len(parts), 2):                   # 짝수 칸이 수식·코드 바깥의 글이다
        parts[i] = _BARE.sub(lambda m: f"${m[0]}$", parts[i].replace("~", r"\~"))
    for i in range(1, len(parts), 2):
        if re.fullmatch(r"\$\s.*|\$[^$]*\s\$", parts[i]):
            parts[i] = f"${parts[i].strip('$').strip()}$"
    return "".join(parts)


def plain(text) -> str:
    """제목처럼 수식을 그릴 수 없는 곳에 쓸 글."""
    return re.sub(r"\\(?=[A-Za-z])|[${}]", "", str(text))
