"""교사 화면: 새 문제지 · 검토 결과 · 내 문제지 · 내 수업 자료"""
import base64
import time
from pathlib import Path

import streamlit as st

from core import db, rag
from core.config import PDF_DIR
from core.generator import generate_worksheet
from core.pdf_maker import CIRCLED, estimate_pages, make_answer_key_pdf, make_worksheet_pdf
from views.common import FILE_ICON, badge, esc, goto, md, page_head, section, show_error, steps

DEFAULTS = {"ws_subject": "통합사회", "ws_range": "", "ws_mc": 15, "ws_sa": 5}
MENUS = ["새 문제지", "검토 결과", "내 문제지", "내 수업 자료"]


@st.cache_data(show_spinner=False)
def _estimate(n_mc, n_sa):
    return estimate_pages(n_mc, n_sa)


def _delete_material(user_id, material_id, filename):
    try:
        rag.delete_material(user_id, material_id)       # 색인을 먼저 지워야 실패해도 목록에 남아 다시 시도할 수 있다
        db.delete_material(user_id, material_id)
        st.toast(f"{filename} 자료를 삭제했어요.")
    except Exception as e:
        show_error(e)


def _materials_list(user):
    mats = db.list_materials(user["id"])
    if not mats:
        st.caption("아직 등록한 자료가 없어요.")
    for m in mats:
        state = badge("색인 완료", "ok") if m["chunks"] else badge("텍스트 없음", "bad")
        with st.container(key=f"file_{m['id']}", horizontal=True, vertical_alignment="center", gap="xsmall"):
            md(f'<div class="file-row">{FILE_ICON}<span class="name">{esc(m["filename"])}</span>'
               f'<span class="muted">{m["chunks"]}개 청크</span>{state}</div>')
            with st.popover(":material/more_vert:", type="tertiary", width="content", key=f"file_menu_{m['id']}",
                            help="메뉴"):
                st.button("삭제", key=f"file_del_{m['id']}", icon=":material/delete:", type="tertiary",
                          width="stretch", on_click=_delete_material, args=(user["id"], m["id"], m["filename"]))
    return mats


def _reset_conditions():
    st.session_state.update(DEFAULTS)


def page_new(user):
    page_head("새 문제지 만들기", "업로드한 수업 자료를 근거로 문항을 만들고, 정답을 다시 풀어 검증한 뒤 A4 PDF로 만들어요.")
    steps(["자료 업로드", "조건 입력", "생성·정답 검증", "검토·PDF 저장"], 2)

    with st.container(key="card_upload"):
        section("① 수업 자료 업로드")
        files = st.file_uploader("교재·수업자료 (PDF, TXT)", type=["pdf", "txt"], accept_multiple_files=True, label_visibility="collapsed",
                                 key=f"mat_up_{st.session_state.get('mat_nonce', 0)}")
        st.caption("올린 자료는 텍스트 추출 → 청크 분할 → 임베딩 후 내 계정 전용 DB에 저장돼요.")
        if files and st.button("자료 등록", type="primary"):
            for f in files:
                with st.spinner(f"{f.name} 색인 중…"):
                    try:
                        text = rag.extract_text(f.getvalue(), f.name)
                        mid = db.add_material(user["id"], f.name, 0)
                        n = rag.index_material(user["id"], mid, f.name, text)
                        db.update_material_chunks(user["id"], mid, n)
                        if n == 0:
                            st.warning(f"{f.name}: 텍스트를 추출하지 못했어요. 스캔 PDF라면 텍스트가 있는 파일을 올려 주세요.")
                    except Exception as e:
                        show_error(e)
            st.session_state["mat_nonce"] = st.session_state.get("mat_nonce", 0) + 1
            st.rerun()
        mats = _materials_list(user)

    with st.container(key="card_conditions"):
        section("② 출제 조건")
        for k, v in DEFAULTS.items():
            st.session_state.setdefault(k, v)
        c1, c2 = st.columns(2)
        subject = c1.text_input("과목명", key="ws_subject")
        unit_range = c2.text_input("단원 범위", placeholder="예: 1단원 ~ 3단원", key="ws_range")
        n_mc = c1.number_input("객관식 문항 수", 0, 40, key="ws_mc")
        n_sa = c2.number_input("주관식 문항 수", 0, 15, key="ws_sa")

        if n_mc + n_sa > 0:
            try:
                est = _estimate(int(n_mc), int(n_sa))
                msg = f"예상 분량 <b>A4 {est['pages']}페이지</b> · 문항 높이로 계산했어요 (문항 간격 {est['gap']}pt, 서술형 답안 칸 {est['sa_box']}pt)."
                if not est["in_target"]:
                    msg += " 문항 수 때문에 5~6페이지를 맞추기 어려워요. 문항 수를 조정해 보세요."
                st.markdown(f'<div class="info">{msg}</div>', unsafe_allow_html=True)
            except Exception as e:
                st.caption(f"분량 계산 불가: {e}")

        ready = bool(subject.strip() and unit_range.strip() and (n_mc + n_sa) > 0 and any(m["chunks"] for m in mats))
        if not any(m["chunks"] for m in mats):
            st.caption("수업 자료를 먼저 등록해야 문제지를 만들 수 있어요.")
        with st.container(horizontal=True, horizontal_alignment="right"):
            st.button("초기화", on_click=_reset_conditions)
            start = st.button("문제지 생성", type="primary", disabled=not ready)
        if start:
            _run_generation(user, subject.strip(), unit_range.strip(), int(n_mc), int(n_sa))


def _run_generation(user, subject, unit_range, n_mc, n_sa):
    bar = st.progress(0.0, text="준비 중")
    try:
        result = generate_worksheet(user["id"], subject, unit_range, n_mc, n_sa,
                                    progress=lambda msg, p: bar.progress(min(p, 1.0), text=msg))
        out_dir = PDF_DIR / f"user_{user['id']}"
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        pdf_path = out_dir / f"worksheet_{stamp}.pdf"
        key_path = out_dir / f"answer_key_{stamp}.pdf"
        bar.progress(0.95, text="A4 PDF 조판")
        layout = make_worksheet_pdf(str(pdf_path), subject, unit_range, result["items"])
        make_answer_key_pdf(str(key_path), subject, unit_range, result["items"])
        result["stats"]["layout"] = layout
        ws_id = db.save_worksheet(user["id"], subject, unit_range, n_mc, n_sa, result["items"], result["stats"],
                                  str(pdf_path), str(key_path), layout["pages"])
        st.session_state["current_ws"] = ws_id
        goto("검토 결과")
    except Exception as e:
        bar.empty()
        show_error(e)


def _needs_check(it):
    return bool(it.get("retries") or not it.get("verified", True) or it["review"]["relevance"] != "ok"
                or not it["review"]["appropriate"])


def _item_card(it):
    with st.container(key=f"card_{'warn' if _needs_check(it) else 'item'}_{it['no']}"):
        tags = [f'<b style="margin-right:8px">{it["no"]}번 · {"객관식" if it["type"] == "mc" else "주관식"}</b>']
        if it["type"] == "mc":
            tags.append(badge("독립 풀이 일치", "ok") if it.get("verified") else badge("검증 실패 · 직접 확인 필요", "bad"))
        if it.get("retries"):
            tags.append(badge(f"재생성 {it['retries']}회", "warn"))
        if it["review"]["typo_fixes"]:
            tags.append(badge("오타 교정", "gray"))
        if it["review"]["relevance"] != "ok":
            tags.append(badge("본문 연관성 약함", "warn"))
        if not it["review"]["appropriate"]:
            tags.append(badge("적절성 검토 필요", "warn"))
        tags.append(badge(f"근거: {it.get('source_label', '')}", "gray"))
        st.markdown("".join(tags), unsafe_allow_html=True)

        history = it.get("regen_history", [])
        if history:
            result = "새 문항은 검증을 통과했어요." if it.get("verified") else "새 문항도 검증을 통과하지 못했어요."
            md(f'<div class="note">이전 초안이 검증에서 탈락해 {len(history)}번 다시 만들었어요. {result}</div>')
            with st.expander("이전 초안 보기"):
                for h in history:
                    md(f'<div class="passage"><b>{esc(h["question"] or "(빈 문항)")}</b><br>탈락 이유: {esc(h["reason"])}</div>')
        if it.get("verify_note"):
            md(f'<div class="note">{esc(it["verify_note"])}</div>')

        md(f'<div class="question">{esc(it["question"])}</div>')
        if it.get("passage"):
            st.markdown(f'<div class="passage">{esc(it["passage"])}</div>', unsafe_allow_html=True)
        if it["type"] == "mc":
            rows = []
            for i, c in enumerate(it["choices"]):
                is_ans = i + 1 == it["answer"]
                rows.append(f'<div class="choice {"ans" if is_ans else ""}">{CIRCLED[i]} {esc(c)}{" (정답)" if is_ans else ""}</div>')
            st.markdown("".join(rows), unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="choice ans">모범 답안: {esc(it["answer"])}</div>', unsafe_allow_html=True)

        for f in it["review"]["typo_fixes"]:
            md(f'<div class="choice">교정: <s style="color:#8A90A2">{esc(f["before"])}</s> → {esc(f["after"])}</div>')
        if it["review"].get("comment"):
            st.caption(f"검토 의견: {it['review']['comment']}")
        with st.expander("해설"):
            st.write(it.get("explanation", ""))


@st.cache_data(show_spinner=False, max_entries=20)
def _pdf_thumbs(path, mtime):
    """문제지 PDF 앞 6쪽을 작은 이미지로 바꾼다. mtime은 파일이 바뀌면 다시 그리게 하는 캐시 키."""
    import io

    import pypdfium2

    pdf = pypdfium2.PdfDocument(path)
    out = []
    try:
        for i in range(min(len(pdf), 6)):
            buf = io.BytesIO()
            pdf[i].render(scale=0.5).to_pil().convert("RGB").save(buf, "JPEG", quality=80)
            out.append(base64.b64encode(buf.getvalue()).decode())
    finally:
        pdf.close()
    return out


def _pdf_preview(path):
    if not path or not Path(path).exists():
        return
    try:
        thumbs = _pdf_thumbs(path, Path(path).stat().st_mtime)
    except Exception:                       # 미리보기가 안 돼도 다운로드는 할 수 있어야 한다
        st.caption("미리보기를 만들지 못했어요.")
        return
    md('<div class="pdf-grid">' + "".join(
        f'<img src="data:image/jpeg;base64,{t}" alt="{i}쪽 미리보기">' for i, t in enumerate(thumbs, 1)) + "</div>")


def _downloads(ws, key_prefix):
    for label, path, name in (("PDF 다운로드 (문제지)", ws["pdf_path"], "문제지"),
                              ("PDF 다운로드 (정답지)", ws["key_path"], "정답지")):
        if path and Path(path).exists():
            st.download_button(label, Path(path).read_bytes(), width="stretch",
                               type="primary" if name == "문제지" else "secondary",
                               file_name=f"{ws['subject']}_{name}_{ws['id']}.pdf", mime="application/pdf",
                               key=f"{key_prefix}_{name}_{ws['id']}")


def page_review(user):
    ws = None
    if st.session_state.get("current_ws"):
        ws = db.get_worksheet(user["id"], st.session_state["current_ws"])
    if ws is None:
        latest = db.list_worksheets(user["id"])
        ws = latest[0] if latest else None
    if ws is None:
        page_head("검토 결과")
        st.info("아직 만든 문제지가 없어요. '새 문제지'에서 먼저 만들어 주세요.")
        return

    s = ws["stats"]
    page_head(f"검토 결과 · {ws['subject']} {ws['unit_range']}",
              f"객관식 {ws['n_mc']} · 주관식 {ws['n_sa']} · 생성 후 정답을 가리고 다시 풀어 검증했어요.")
    passed = "ok" if s["mc_verified"] == s["mc_total"] else "warn"
    cards = [("전체 문항", s["total"], ""), ("단일 정답 검증 통과", f"{s['mc_verified']} / {s['mc_total']}", passed),
             ("재생성한 문항", s["regenerated"], "warn" if s["regenerated"] else ""), ("오타 교정", s["typo_fixed"], "")]
    md('<div class="stats">' + "".join(
        f'<div class="stat {kind}"><small>{label}</small><b>{value}</b></div>' for label, value, kind in cards) + "</div>")

    left, right = st.columns([2.2, 1], gap="medium")
    with left:
        items = ws["items"]
        show_all = st.session_state.get("show_all_ws") == ws["id"]
        priority = sorted(items, key=lambda x: (not (_needs_check(x) or x["review"]["typo_fixes"]
                                                    or x["review"]["comment"]), x["no"]))
        shown = items if show_all else priority[:5]
        if len(items) > 5 and not show_all:
            st.caption("확인이 필요한 문항부터 5개를 보여 줘요.")
        for it in shown:
            _item_card(it)
        if len(items) > 5:
            label = "접기" if show_all else f"나머지 {len(items) - 5}문항 펼치기"
            if st.button(label, type="tertiary", width="stretch"):
                st.session_state["show_all_ws"] = None if show_all else ws["id"]
                st.rerun()
    with right:
        with st.container(key="card_pdf"):
            section("PDF 미리보기", small=True)
            _pdf_preview(ws["pdf_path"])
            lay = s.get("layout", {})
            md(f"A4 · {ws['pages']}페이지 · " + ("조건 충족" if lay.get("in_target") else "5~6쪽 범위 밖"))
            md(badge("내 문제지에 저장됨", "ok"))
            _downloads(ws, "review")
            if st.button("조건 바꿔 다시 만들기", type="tertiary", width="stretch"):
                goto("새 문제지")


def page_list(user):
    page_head("내 문제지")
    rows = db.list_worksheets(user["id"])
    if not rows:
        st.info("저장된 문제지가 없어요.")
    for ws in rows:
        with st.container(key=f"card_ws_{ws['id']}"):
            c1, c2 = st.columns([3, 2])
            c1.markdown(f"**{esc(ws['subject'])} · {esc(ws['unit_range'])}**", unsafe_allow_html=True)
            c1.caption(f"{ws['created_at']} · 문항 {ws['stats']['total']}개 · {ws['pages']}페이지 · "
                       f"단일 정답 {ws['stats']['mc_verified']}/{ws['stats']['mc_total']}")
            if c1.button("검토 결과 보기", key=f"open_{ws['id']}"):
                st.session_state["current_ws"] = ws["id"]
                goto("검토 결과")
            with c2:
                _downloads(ws, "list")


def page_materials(user):
    page_head("내 수업 자료", "이 계정에서만 검색되는 자료예요. 새 자료는 '새 문제지'에서 올릴 수 있어요.")
    with st.container(key="card_materials"):
        _materials_list(user)


def render(user, menu):
    {"새 문제지": page_new, "검토 결과": page_review, "내 문제지": page_list, "내 수업 자료": page_materials}[menu](user)
