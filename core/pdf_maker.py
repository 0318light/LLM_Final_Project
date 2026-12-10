"""A4 문제지·정답지 PDF 조판 (reportlab).

LLM은 문항 데이터만 만들고, 레이아웃은 이 코드가 고정한다.
문항마다 높이를 계산해 페이지에 채우고, 문항 간격과 주관식 답안 칸 높이를 조정해
목표 페이지 수(5~6쪽)에 맞춘다.
"""
import os
import re
from itertools import product

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from core.config import FONT_CANDIDATES, TARGET_PAGES

PAGE_W, PAGE_H = A4
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 50, 54, 54
HEADER_H = 78                      # 첫 페이지 머리말(과목·이름란)
CONTENT_W = PAGE_W - 2 * MARGIN_X
BODY, BODY_LH = 10.5, 16           # 본문 글자 크기, 줄 높이
SMALL, SMALL_LH = 9.5, 14          # 제시문
NUM_INDENT = 22                    # 문항 번호 들여쓰기
CIRCLED = ["①", "②", "③", "④", "⑤"]
FONT = "KR"
_font_ready = False


def _register_font():
    global _font_ready
    if _font_ready:
        return
    for path in FONT_CANDIDATES:
        if path and os.path.exists(path):
            pdfmetrics.registerFont(TTFont(FONT, path))
            _font_ready = True
            return
    raise RuntimeError("한글 폰트를 찾지 못했습니다. fonts/NanumGothic.ttf 를 넣거나 .env 의 KOREAN_FONT 를 지정해 주세요.")


def _w(text, size):
    return pdfmetrics.stringWidth(text, FONT, size)


def wrap(text: str, size: float, width: float) -> list[str]:
    """띄어쓰기 단위로 줄을 나누고, 한 단어가 너무 길면 글자 단위로 자른다."""
    lines = []
    for para in str(text).split("\n"):
        line = ""
        for tok in re.findall(r"\S+\s*", para) or [""]:
            if _w(line + tok, size) <= width:
                line += tok
                continue
            if line:
                lines.append(line.rstrip())
                line = ""
            while _w(tok, size) > width:          # 긴 단어 강제 줄바꿈
                cut = len(tok)
                while cut > 1 and _w(tok[:cut], size) > width:
                    cut -= 1
                lines.append(tok[:cut])
                tok = tok[cut:]
            line = tok
        lines.append(line.rstrip())
    return lines


# ---------- 높이 계산 ----------
def _item_blocks(item: dict):
    """문항을 (종류, 줄 목록) 블록으로 나눈다. 높이 계산과 그리기에 같이 쓴다."""
    inner = CONTENT_W - NUM_INDENT
    blocks = [("q", wrap(item.get("question", ""), BODY, inner))]
    if item.get("passage"):
        blocks.append(("p", wrap(item["passage"], SMALL, inner - 16)))
    if item.get("type") == "mc":
        for i, c in enumerate(item.get("choices", [])[:5]):
            blocks.append(("c", wrap(f"{CIRCLED[i]} {c}", BODY, inner - 8)))
    return blocks


def item_height(item: dict, sa_box: float) -> float:
    h = 0
    for kind, lines in _item_blocks(item):
        if kind == "p":
            h += len(lines) * SMALL_LH + 14 + 6
        elif kind == "c":
            h += len(lines) * BODY_LH
        else:
            h += len(lines) * BODY_LH + 4
    if item.get("type") == "sa":
        h += sa_box + 6
    return h


def paginate(items: list[dict], gap: float, sa_box: float) -> list[list[int]]:
    pages, cur = [], []
    avail = PAGE_H - MARGIN_TOP - MARGIN_BOTTOM - HEADER_H
    used = 0
    for idx, it in enumerate(items):
        h = item_height(it, sa_box)
        if cur and used + h > avail:
            pages.append(cur)
            cur, used = [], 0
            avail = PAGE_H - MARGIN_TOP - MARGIN_BOTTOM
        cur.append(idx)
        used += h + gap
    if cur:
        pages.append(cur)
    return pages


def plan_layout(items: list[dict], target=TARGET_PAGES) -> dict:
    """간격(gap)과 주관식 답안 칸(sa_box)을 바꿔 가며 목표 페이지 수에 가장 가까운 조합을 고른다."""
    _register_font()
    default = (20, 100)
    best = None
    for gap, box in product(range(10, 62, 4), range(50, 251, 10)):
        n = len(paginate(items, gap, box))
        miss = 0 if target[0] <= n <= target[1] else min(abs(n - target[0]), abs(n - target[1]))
        cost = (miss, abs(gap - default[0]) + abs(box - default[1]) / 4)
        if best is None or cost < best[0]:
            best = (cost, gap, box, n)
    _, gap, box, n = best
    return {"gap": gap, "sa_box": box, "pages": n, "in_target": best[0][0] == 0}


def estimate_pages(n_mc: int, n_sa: int) -> dict:
    """조건 입력 화면용 예상 분량. 평균 길이의 가상 문항으로 계산한다."""
    q = "다음 자료에 나타난 내용을 바탕으로 설명한 것으로 가장 적절한 것은 무엇인지 고르시오. " * 1
    mc = {"type": "mc", "question": q, "passage": "", "choices": ["보기 내용이 들어가는 자리입니다 예시 문장"] * 5}
    sa = {"type": "sa", "question": q + "근거를 들어 서술하시오.", "passage": ""}
    return plan_layout([mc] * n_mc + [sa] * n_sa)


# ---------- 그리기 ----------
def _header(c, subject, unit_range, total):
    top = PAGE_H - MARGIN_TOP
    c.setFont(FONT, 18)
    c.drawString(MARGIN_X, top - 18, f"{subject} 평가 문제지")
    c.setFont(FONT, 10)
    c.drawString(MARGIN_X, top - 38, f"범위: {unit_range}    문항 수: {total}")
    c.drawRightString(PAGE_W - MARGIN_X, top - 38, "학번 ________   이름 ______________")
    c.setLineWidth(1.2)
    c.line(MARGIN_X, top - 52, PAGE_W - MARGIN_X, top - 52)


def _footer(c, page, total):
    c.setFont(FONT, 9)
    c.drawCentredString(PAGE_W / 2, MARGIN_BOTTOM - 26, f"- {page} / {total} -")


def _draw_item(c, item, no, y, sa_box):
    x0 = MARGIN_X + NUM_INDENT
    c.setFont(FONT, BODY)
    c.drawString(MARGIN_X, y - BODY, f"{no}.")
    for kind, lines in _item_blocks(item):
        if kind == "q":
            for ln in lines:
                c.setFont(FONT, BODY)
                c.drawString(x0, y - BODY, ln)
                y -= BODY_LH
            y -= 4
        elif kind == "p":
            box_h = len(lines) * SMALL_LH + 14
            c.setLineWidth(0.6)
            c.rect(x0, y - box_h, CONTENT_W - NUM_INDENT, box_h)
            yy = y - 7
            c.setFont(FONT, SMALL)
            for ln in lines:
                c.drawString(x0 + 8, yy - SMALL, ln)
                yy -= SMALL_LH
            y -= box_h + 6
        else:
            c.setFont(FONT, BODY)
            for j, ln in enumerate(lines):
                c.drawString(x0 + 8 + (0 if j == 0 else 14), y - BODY, ln)
                y -= BODY_LH
    if item.get("type") == "sa":
        c.setLineWidth(0.6)
        c.rect(x0, y - sa_box, CONTENT_W - NUM_INDENT, sa_box)
        c.setFont(FONT, 8)
        c.drawString(x0 + 6, y - 12, "답")
        y -= sa_box + 6
    return y


def make_worksheet_pdf(path: str, subject: str, unit_range: str, items: list[dict]) -> dict:
    _register_font()
    layout = plan_layout(items)
    pages = paginate(items, layout["gap"], layout["sa_box"])
    c = canvas.Canvas(path, pagesize=A4)
    c.setTitle(f"{subject} 문제지")
    for p, idxs in enumerate(pages, start=1):
        y = PAGE_H - MARGIN_TOP
        if p == 1:
            _header(c, subject, unit_range, len(items))
            y -= HEADER_H
        for idx in idxs:
            y = _draw_item(c, items[idx], idx + 1, y, layout["sa_box"]) - layout["gap"]
        _footer(c, p, len(pages))
        c.showPage()
    c.save()
    return {**layout, "pages": len(pages)}


def make_answer_key_pdf(path: str, subject: str, unit_range: str, items: list[dict]):
    _register_font()
    c = canvas.Canvas(path, pagesize=A4)
    c.setTitle(f"{subject} 정답지")
    y = PAGE_H - MARGIN_TOP
    c.setFont(FONT, 16)
    c.drawString(MARGIN_X, y - 16, f"{subject} 정답 및 해설  ({unit_range})")
    y -= 40
    for n, it in enumerate(items, start=1):
        ans = CIRCLED[it["answer"] - 1] if it["type"] == "mc" and 1 <= it.get("answer", 0) <= 5 else str(it.get("answer", ""))
        lines = wrap(f"{n}. 정답: {ans}", BODY, CONTENT_W) + wrap(f"해설: {it.get('explanation', '')}", SMALL, CONTENT_W - 12)
        need = len(lines) * BODY_LH + 10
        if y - need < MARGIN_BOTTOM:
            c.showPage()
            y = PAGE_H - MARGIN_TOP
        for k, ln in enumerate(lines):
            c.setFont(FONT, BODY if k == 0 else SMALL)
            c.drawString(MARGIN_X + (0 if k == 0 else 12), y - BODY, ln)
            y -= BODY_LH
        y -= 10
    c.save()
