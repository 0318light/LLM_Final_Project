"""학생 화면: 새 풀이(사진 등록·판독) · 풀이 중인 문제(인식 확인·풀이) · 내 풀이 기록"""
import base64
import time

import streamlit as st

from core import db, tutor
from core.config import UPLOAD_DIR
from core.llm import tts
from core.mathtext import plain, to_markdown
from core.vision import check_page, to_jpeg
from views.common import badge, esc, goto, md, page_head, section, show_error, steps

MENUS = ["새 풀이", "공유 문제지", "풀이 중인 문제", "내 풀이 기록"]
QUICK = {"힌트만": "힌트만 주세요. 정답은 말하지 말아 주세요.",
         "더 쉽게": "더 쉽게 설명해 주세요.",
         "예시 더": "비슷한 예시를 더 보여 주세요."}
SHARED_QUICK = {"더 쉽게": "더 쉽게 설명해 주세요.",
                "예시 더": "비슷한 예시를 더 보여 주세요.",
                "오답 이유": "내 답이 왜 틀렸는지 핵심만 설명해 주세요."}


def _pages():
    return st.session_state.setdefault("pages", [])


def _check(page):
    with st.spinner(f"{page['name']} 판독 중…"):
        try:
            page["result"] = check_page(page["data"])
        except Exception as e:
            page["result"] = {"ok": False, "stage": 2, "reason": f"판독 중 오류: {e}", "problems": []}


@st.cache_data(show_spinner=False, max_entries=60)
def _thumb(data: bytes) -> str:
    try:
        return base64.b64encode(to_jpeg(data, 500)).decode()
    except Exception:                       # 열 수 없는 이미지는 빈 썸네일로 둔다
        return ""


def _page_card(idx, p):
    r = p["result"] or {}
    ok = bool(r.get("ok"))
    with st.container(key=f"page_{'ok' if ok else 'bad'}_{idx}"):
        thumb = _thumb(p["data"])
        style = f' style="background-image:url(data:image/jpeg;base64,{thumb})"' if thumb else ""
        tag = badge("통과", "ok") if ok else badge("재촬영", "bad")
        md(f'<div class="thumb"{style}></div>')
        md(f'<div class="page-title">{idx + 1}페이지 {tag}</div>')
        if ok:
            md(f'<span class="muted">문제 {len(r["problems"])}개 인식</span>')
            return
        stage = "1차 검사" if r.get("stage") == 1 else "2차 판독"
        md(f'<span class="muted">{stage}: {esc(r.get("reason", ""))}</span>')
        with st.popover("다시 찍기", width="stretch"):
            new = st.file_uploader("다시 찍은 사진", type=["jpg", "jpeg", "png"],
                                   key=f"retake_{idx}_{st.session_state.get('up_nonce', 0)}",
                                   label_visibility="collapsed")
            if new and st.button("다시 판독", key=f"recheck_{idx}", type="primary", width="stretch"):
                p.update(name=new.name, data=new.getvalue())
                _check(p)
                st.rerun()


def page_upload(user):
    page_head("문제지 사진 올리기", "페이지마다 한 장씩 찍어 올려 주세요. 읽을 수 없는 페이지는 풀지 않고 다시 찍도록 알려드려요.")
    pages = _pages()
    done = 2 if pages else 1
    steps(["사진 등록", "판독 검사", "인식 확인", "풀이·해설"], done)

    files = st.file_uploader("문제지 사진 (JPG, PNG)",
                             type=["jpg", "jpeg", "png"], accept_multiple_files=True, label_visibility="collapsed",
                             key=f"page_up_{st.session_state.get('up_nonce', 0)}")
    c1, c2 = st.columns([1, 1])
    if files and c1.button("판독 시작", type="primary", width="stretch"):
        st.session_state["pages"] = pages = [{"name": f.name, "data": f.getvalue(), "result": None} for f in files]
        st.session_state["solutions"] = {}
        st.session_state["prob_idx"] = 0
        for p in pages:
            _check(p)
        st.session_state["up_nonce"] = st.session_state.get("up_nonce", 0) + 1
        st.rerun()
    if pages and c2.button("새로 시작", width="stretch"):
        st.session_state["pages"] = []
        st.session_state["solutions"] = {}
        st.session_state["prob_idx"] = 0
        st.rerun()

    if not pages:
        return

    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        section(f"판독 결과 · {len(pages)}페이지")
        st.markdown('<span class="muted">1차 선명도·해상도 검사 → 2차 AI 판독</span>', unsafe_allow_html=True,
                    width="content")
    per_row = 4
    for row in range(0, len(pages), per_row):
        cols = st.columns(per_row)
        for i, p in enumerate(pages[row:row + per_row]):
            with cols[i]:
                _page_card(row + i, p)

    ok_pages = [i + 1 for i, p in enumerate(pages) if (p["result"] or {}).get("ok")]
    n_prob = sum(len(p["result"]["problems"]) for p in pages if (p["result"] or {}).get("ok"))
    bad = [i + 1 for i, p in enumerate(pages) if not (p["result"] or {}).get("ok")]
    with st.container(key="summary_bar"):
        if not ok_pages:
            md("통과한 페이지가 없어요. 위 안내에 따라 다시 찍어 올려 주세요.")
            return
        msg = f"통과한 {', '.join(map(str, ok_pages))}페이지의 문제 {n_prob}개를 먼저 확인할 수 있어요."
        if bad:
            msg += f" {', '.join(map(str, bad))}페이지는 다시 찍으면 이어서 풀어요."
        c1, c2 = st.columns([3, 1], vertical_alignment="center")
        c1.markdown(msg)
        if c2.button("인식 결과 확인하기", type="primary", width="stretch"):
            goto("풀이 중인 문제")


def _save_image(user, data: bytes) -> str:
    d = UPLOAD_DIR / f"user_{user['id']}"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"page_{time.strftime('%Y%m%d_%H%M%S')}_{abs(hash(data)) % 10**6}.jpg"
    path.write_bytes(data)
    return str(path)


def _show_problem(prob, key):
    st.markdown(to_markdown(f"{prob.get('no', '')}. {prob.get('question', '')}".replace(". ", "\\. ", 1)))
    if prob.get("passage"):
        with st.container(key=f"passage_q_{key}"):
            st.markdown(to_markdown(prob["passage"]))
    choices = [f"{tutor.CIRCLED[i] if i < 8 else i + 1} {c}" for i, c in enumerate(prob.get("choices", []))]
    for row in range(0, len(choices), 2):
        for col, text in zip(st.columns(2), choices[row:row + 2]):
            col.markdown(to_markdown(text))


def _show_solution(sol, key):
    st.markdown("\n".join(f"{n}. {to_markdown(x)}" for n, x in enumerate(sol.get("steps", []), start=1)))
    if sol.get("explanation"):
        with st.container(key=f"passage_s_{key}"):
            st.markdown("**해설** · " + to_markdown(sol["explanation"]))


def _select_problem(i):
    st.session_state["prob_idx"] = i


def page_solve(user):
    pages = _pages()
    problems = [(pi, j, p) for pi, pg in enumerate(pages) if (pg["result"] or {}).get("ok")
                for j, p in enumerate(pg["result"]["problems"])]
    if not problems:
        page_head("인식 확인과 풀이")
        st.info("판독을 통과한 문제가 없어요. '새 풀이'에서 사진을 먼저 올려 주세요.")
        return
    sols = st.session_state.setdefault("solutions", {})

    choice = min(st.session_state.get("prob_idx", 0), len(problems) - 1)
    pi, j, prob = problems[choice]
    key = f"{pi}-{j}"
    page_head("인식 확인과 풀이", f"{pi + 1}페이지 · 문제 {len(pages[pi]['result']['problems'])}개 중 {j + 1}번째")
    many = len({x[0] for x in problems}) > 1
    with st.container(horizontal=True, gap="xsmall"):
        for i, (ppi, pj, p) in enumerate(problems):
            solved = f"{ppi}-{pj}" in sols
            state = "cur" if i == choice else "done" if solved else "todo"
            label = f"{f'{ppi + 1}p ' if many else ''}{p.get('no') or pj + 1}번{' 완료' if solved else ''}"
            st.button(label, key=f"pill_{state}_{i}", on_click=_select_problem, args=(i,))

    with st.container(key="recog_card"):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            section("인식된 문제 · 원문과 같은지 확인해 주세요", small=True)
            with st.popover("사진 원본 보기"):
                st.image(pages[pi]["data"], width="stretch")
        with st.container(key="problem_box"):
            _show_problem(prob, key)
        c1, c2 = st.columns(2)
        if key not in sols:
            if c1.button("맞아요, 풀어 주세요", type="primary", width="stretch"):
                with st.spinner("풀이 중…"):
                    try:
                        sol = tutor.solve(prob)
                        rid = db.save_record(user["id"], prob, sol, _save_image(user, pages[pi]["data"]))
                        sols[key] = {"record_id": rid, "solution": sol, "chat": []}
                        st.rerun()
                    except Exception as e:
                        show_error(e)
        else:
            c1.markdown('<div class="confirmed">확인 완료 · 풀이를 보고 있어요</div>', unsafe_allow_html=True)
        if c2.button("다르게 인식됐어요 · 다시 찍기", width="stretch"):
            pages[pi]["result"] = {"ok": False, "stage": 2, "problems": [],
                                   "reason": f"학생이 {prob.get('no', j + 1)}번 인식 오류를 알렸어요. 다시 찍어 주세요."}
            goto("새 풀이")

    if key not in sols:
        return
    entry = sols[key]
    sol = entry["solution"]
    with st.container(key="card_solution"):
        c1, c2 = st.columns([3, 1], vertical_alignment="center")
        label = tutor.answer_label(prob, sol)
        if len(label) <= 3:
            c1.markdown(f'<div class="answer"><span class="muted">정답</span><span class="answer-chip">{esc(label)}</span></div>',
                        unsafe_allow_html=True)
        else:
            c1.markdown("**정답** · " + to_markdown(label))
        if sol.get("confidence") == "low":
            c1.markdown(badge("AI 확신 낮음 · 선생님께 확인해 보세요", "warn"), unsafe_allow_html=True)
        if c2.button("해설 듣기", icon=":material/volume_up:", width="stretch"):
            try:
                with st.spinner("음성 만드는 중…"):
                    entry["audio"] = tts(tutor.narration(prob, sol))
            except Exception as e:
                show_error(e)
        if entry.get("audio"):
            st.audio(entry["audio"], format="audio/wav" if entry["audio"][:4] == b"RIFF" else "audio/mp3")
        section("풀이 과정", small=True)
        _show_solution(sol, key)

    with st.container(key="card_ask"):
        section("더 물어보기", small=True)
        for n, m in enumerate(entry["chat"]):
            with st.container(key=f"bubble_{'user' if m['role'] == 'user' else 'ai'}_{key}_{n}"):
                st.markdown(to_markdown(m["content"]))
        asked = None
        with st.container(horizontal=True, gap="xsmall"):
            for label, text in QUICK.items():
                if st.button(label, key=f"q_{key}_{label}"):
                    asked = text
        with st.form(f"ask_{key}", clear_on_submit=True, border=False):
            c1, c2 = st.columns([5, 1])
            msg = c1.text_input("질문", placeholder="이 문제에 대해 궁금한 점을 입력하세요", label_visibility="collapsed")
            if c2.form_submit_button("보내기", type="primary", width="stretch") and msg.strip():
                asked = msg.strip()
        if asked:
            with st.spinner("답변 중…"):
                try:
                    reply = tutor.followup(prob, sol, entry["chat"], asked)
                    entry["chat"] += [{"role": "user", "content": asked}, {"role": "assistant", "content": reply}]
                    db.update_record_chat(user["id"], entry["record_id"], entry["chat"])
                    st.rerun()
                except Exception as e:
                    show_error(e)


def page_history(user):
    page_head("내 풀이 기록")
    rows = db.list_records(user["id"])
    if not rows:
        st.info("저장된 풀이 기록이 없어요.")
    for r in rows:
        p, s = r["problem"], r["solution"]
        with st.expander(f"{r['created_at']} · {plain(p.get('question', ''))[:40]}"):
            _show_problem(p, f"h{r['id']}")
            st.markdown("**정답** · " + to_markdown(tutor.answer_label(p, s)))
            _show_solution(s, f"h{r['id']}")
            for m in r["chat"]:
                st.markdown(f"**{'나' if m['role'] == 'user' else 'AI'}**: {to_markdown(m['content'])}")


def _shared_answer_text(it, val):
    if it.get("type") == "mc":
        try:
            n = int(val)
            return tutor.CIRCLED[n - 1] if 1 <= n <= len(tutor.CIRCLED) else "(미응답)"
        except (TypeError, ValueError):
            return "(미응답)"
    return str(val or "").strip() or "(미응답)"


def _render_shared_solve_form(user, sub):
    ws_id = sub["worksheet_id"]
    if not sub["is_shared"] and not sub["submitted_at"]:
        st.warning("선생님이 현재 이 문제지의 공유를 중지해 답안을 제출할 수 없어요.")
        return

    prev = sub.get("answers") or {}
    with st.form(f"shared_submit_{ws_id}", border=False):
        draft_answers = {}
        for idx, it in enumerate(sub["items"], start=1):
            no = it.get("no", idx)
            key = str(no)
            with st.container(key=f"card_shared_q_{ws_id}_{key}"):
                kind_label = "객관식" if it.get("type") == "mc" else "주관식"
                md(badge(f"{no}번 · {kind_label}", "blue"))
                st.markdown(to_markdown(f"{no}\\. {it.get('question', '')}"))
                if it.get("passage"):
                    with st.container(key=f"passage_sh_{ws_id}_{key}"):
                        st.markdown(to_markdown(it["passage"]))
                if it.get("type") == "mc":
                    choices = it.get("choices", [])
                    opts = list(range(len(choices)))
                    prev_val = prev.get(key)
                    prev_idx = prev_val - 1 if isinstance(prev_val, int) and 1 <= prev_val <= len(choices) else None
                    picked = st.radio(
                        f"{no}번 보기", opts, index=prev_idx,
                        format_func=lambda i, cs=choices: to_markdown(f"{tutor.CIRCLED[i]} {cs[i]}"),
                        key=f"sh_mc_{ws_id}_{key}", label_visibility="collapsed",
                    )
                    draft_answers[key] = (picked + 1) if picked is not None else 0
                else:
                    draft_answers[key] = st.text_area(
                        f"{no}번 답안", value=str(prev.get(key) or ""),
                        placeholder="서술형 답안을 입력하세요", key=f"sh_sa_{ws_id}_{key}", height=90,
                    )
        has_sa = any(it.get("type") == "sa" for it in sub["items"])
        use_ai = st.checkbox("서술형 문항도 AI로 함께 채점하기", value=True) if has_sa else False
        c1, c2 = st.columns([3, 1])
        submitted = c1.form_submit_button("제출 및 채점하기", type="primary", width="stretch")
        canceled = c2.form_submit_button("취소", width="stretch") if sub.get("submitted_at") else False

    if canceled:
        st.session_state["retake_shared_ws"] = None
        st.rerun()
    if submitted:
        with st.spinner("답안을 채점하고 있어요…"):
            graded = tutor.grade_submission(sub["items"], draft_answers, use_ai_for_sa=use_ai)
            db.save_student_submission(user["id"], ws_id, draft_answers, graded["results"],
                                       graded["mc_correct"], graded["mc_total"])
        st.session_state["retake_shared_ws"] = None
        st.rerun()


def _render_shared_results(user, sub):
    ws_id = sub["worksheet_id"]
    mc_tot = sub["mc_total"]
    mc_ok = sub["mc_correct"]
    pct = f"{round(mc_ok / mc_tot * 100)}%" if mc_tot else "-"
    sa_cnt = sum(1 for r in sub["results"] if r.get("type") == "sa")
    cards = [
        ("객관식 점수", f"{mc_ok} / {mc_tot}" if mc_tot else "-", "ok" if mc_tot and mc_ok * 10 >= mc_tot * 7 else "warn"),
        ("객관식 정답률", pct, ""),
        ("서술형 문항", f"{sa_cnt}문항", ""),
        ("제출일", (sub.get("submitted_at") or "")[:10], ""),
    ]
    md('<div class="stats">' + "".join(
        f'<div class="stat {kind}"><small>{label}</small><b>{esc(value)}</b></div>' for label, value, kind in cards) + "</div>")

    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    only_wrong = c1.toggle("틀린 문제만 보기", key=f"only_wrong_{ws_id}")
    if sub["is_shared"] and c2.button("다시 풀기", key=f"retake_btn_{ws_id}", width="stretch"):
        st.session_state["retake_shared_ws"] = ws_id
        st.rerun()

    res_map = {r.get("no"): r for r in sub["results"]}
    for idx, it in enumerate(sub["items"], start=1):
        no = it.get("no", idx)
        key = str(no)
        r = res_map.get(no, {})
        ok = r.get("correct")
        if only_wrong and ok is True:
            continue

        card_prefix = "card_warn_sr" if ok is False else "card_sr"
        with st.container(key=f"{card_prefix}_{ws_id}_{key}"):
            status_tag = (badge("정답", "ok") if ok is True
                          else badge("오답", "bad") if ok is False
                          else badge("모범 답안 확인", "gray"))
            kind_tag = badge("객관식" if it.get("type") == "mc" else "주관식", "blue")
            md(f"<b>{no}번</b> {kind_tag} {status_tag}")
            st.markdown(to_markdown(it.get("question", "")))
            if it.get("passage"):
                with st.container(key=f"passage_sr_{ws_id}_{key}"):
                    st.markdown(to_markdown(it["passage"]))

            my_txt = _shared_answer_text(it, r.get("given"))
            ans_txt = _shared_answer_text(it, it.get("answer"))
            if it.get("type") == "mc":
                for ci, ctext in enumerate(it.get("choices", []), start=1):
                    mark = ""
                    if ci == it.get("answer"):
                        mark = " (정답)"
                    elif ci == r.get("given") and ok is False:
                        mark = " (내 선택)"
                    st.markdown(to_markdown(f"{tutor.CIRCLED[ci - 1]} {ctext}{mark}"))
            st.markdown(f"**내 답**: {to_markdown(my_txt)} · **정답**: {to_markdown(ans_txt)}")
            if r.get("feedback"):
                st.caption(f"채점 의견: {r['feedback']}")
            if it.get("explanation"):
                with st.container(key=f"passage_exp_{ws_id}_{key}"):
                    st.markdown("**해설** · " + to_markdown(it["explanation"]))

            chat = sub["chats"].get(key, [])
            with st.expander(f"AI 튜터에게 더 물어보기{f' ({len(chat) // 2})' if chat else ''}"):
                for n, m in enumerate(chat):
                    with st.container(key=f"bubble_{'user' if m['role'] == 'user' else 'ai'}_sh_{ws_id}_{key}_{n}"):
                        st.markdown(to_markdown(m["content"]))
                asked = None
                with st.container(horizontal=True, gap="xsmall"):
                    for label, text in SHARED_QUICK.items():
                        if label == "오답 이유" and ok is not False:
                            continue
                        if st.button(label, key=f"q_sh_{ws_id}_{key}_{label}"):
                            asked = text
                with st.form(f"ask_sh_{ws_id}_{key}", clear_on_submit=True, border=False):
                    qc1, qc2 = st.columns([5, 1])
                    msg = qc1.text_input("질문", placeholder="이 문제에 대해 궁금한 점을 입력하세요",
                                         label_visibility="collapsed")
                    if qc2.form_submit_button("보내기", type="primary", width="stretch") and msg.strip():
                        asked = msg.strip()
                if asked:
                    with st.spinner("답변 중…"):
                        try:
                            sol_ctx = {"answer": it.get("answer", ""), "steps": [],
                                       "explanation": it.get("explanation", "")}
                            prompt_msg = f"(학생이 고른 오답: {my_txt})\n{asked}" if ok is False else asked
                            reply = tutor.followup(it, sol_ctx, chat, prompt_msg)
                            new_chat = chat + [{"role": "user", "content": asked},
                                               {"role": "assistant", "content": reply}]
                            db.update_submission_chat(user["id"], ws_id, key, new_chat)
                            st.rerun()
                        except Exception as e:
                            show_error(e)


def page_shared(user):
    page_head("공유 문제지", "선생님이 공유한 문제지 코드를 입력하면 사진 촬영 없이 바로 풀고 채점받을 수 있어요.")
    with st.container(key="card_join"):
        with st.form("join_ws_form", clear_on_submit=True, border=False):
            c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
            code = c1.text_input("공유 코드 입력", placeholder="선생님께 받은 6자리 코드 (예: A3F9K2)")
            joined = c2.form_submit_button("불러오기", type="primary", width="stretch")
        if joined:
            sub, err = db.join_shared_worksheet(user["id"], code)
            if err:
                st.error(err)
            else:
                st.session_state["current_shared_ws"] = sub["worksheet_id"]
                st.session_state["retake_shared_ws"] = None
                st.rerun()

    subs = db.list_student_submissions(user["id"])
    if not subs:
        st.info("아직 불러온 공유 문제지가 없어요. 선생님께 받은 코드를 위에 입력해 보세요.")
        return

    cur_id = st.session_state.get("current_shared_ws")
    if not any(s["worksheet_id"] == cur_id for s in subs):
        cur_id = subs[0]["worksheet_id"]
        st.session_state["current_shared_ws"] = cur_id

    section("내가 받은 문제지", small=True)
    with st.container(horizontal=True, gap="xsmall"):
        for s in subs:
            state = "cur" if s["worksheet_id"] == cur_id else "done" if s["submitted_at"] else "todo"
            suffix = f" ({s['mc_correct']}/{s['mc_total']})" if s["submitted_at"] and s["mc_total"] else (" (완료)" if s["submitted_at"] else " (풀이 전)")
            label = f"{s['subject']} · {s['unit_range']}{suffix}"
            if st.button(label, key=f"pill_{state}_sh_{s['worksheet_id']}"):
                st.session_state["current_shared_ws"] = s["worksheet_id"]
                st.session_state["retake_shared_ws"] = None
                st.rerun()

    sub = next(s for s in subs if s["worksheet_id"] == cur_id)
    section(f"{sub['subject']} · {sub['unit_range']} ({sub['teacher_name']} 선생님)")
    if not sub["submitted_at"] or st.session_state.get("retake_shared_ws") == cur_id:
        _render_shared_solve_form(user, sub)
    else:
        _render_shared_results(user, sub)


def render(user, menu):
    {"새 풀이": page_upload, "공유 문제지": page_shared,
     "풀이 중인 문제": page_solve, "내 풀이 기록": page_history}[menu](user)
