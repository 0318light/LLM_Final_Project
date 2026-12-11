"""AI 문제 출제·풀이 챗봇

실행: streamlit run app.py
"""
import streamlit as st

from core import db
from views import student, teacher
from views.common import esc, inject_css, logo, md

ROLES = {"teacher": "교사", "student": "학생"}
SESSION_PARAM = "s"                                     # 주소창에 붙는 로그인 토큰 이름 (?s=...)

st.set_page_config(page_title="AI 문제 출제·풀이 챗봇", page_icon="📝", layout="wide")
inject_css()
db.init_db()


def _show_auth(view):
    st.session_state["auth_view"] = view


def _auth_card(title, sub):
    """로그인·회원가입 카드의 공통 머리말. 고른 역할(teacher/student)을 돌려준다."""
    md(f'<div class="login-head">{logo()}<h1>{title}</h1><p>{sub}</p></div>')
    role_label = st.segmented_control("역할", list(ROLES.values()), default="교사", key="login_role", width="stretch",
                                      label_visibility="collapsed") or "교사"
    return next(k for k, v in ROLES.items() if v == role_label)


def login_page():
    with st.container(horizontal_alignment="center"), st.container(key="login_card", width=440):
        if st.session_state.get("auth_view") == "signup":
            _signup_form()
        else:
            _login_form()


def _login_form():
    role = _auth_card("AI 문제 출제·풀이 챗봇", "선생님은 문제지를 만들고, 학생은 사진으로 풀이를 받아요")
    if "signup_done" in st.session_state:                # 방금 가입을 마치고 넘어온 경우 한 번만 보여 준다
        st.success(st.session_state.pop("signup_done"))
    with st.form("login_form", border=False):
        username = st.text_input("아이디", placeholder="아이디를 입력하세요", key="login_id")
        password = st.text_input("비밀번호", type="password", placeholder="비밀번호를 입력하세요")
        submitted = st.form_submit_button("로그인", type="primary", width="stretch")
    if submitted:
        if not username or not password:
            st.warning("아이디와 비밀번호를 입력해 주세요.")
        else:
            user, err = db.authenticate(username.strip(), password, role)
            if err:
                st.error(err)
            else:
                st.session_state.user = user
                st.query_params[SESSION_PARAM] = db.create_session(user["id"])   # 새로고침해도 로그인 유지
                st.rerun()
    st.button("회원가입", width="stretch", on_click=_show_auth, args=("signup",))


def _signup_form():
    role = _auth_card("회원가입", "사용할 역할을 고르고 계정을 만들어 주세요")
    with st.form("signup_form", border=False):
        name = st.text_input("이름", placeholder="이름을 입력하세요")
        username = st.text_input("아이디", placeholder="4자 이상")
        password = st.text_input("비밀번호", type="password", placeholder="8자 이상")
        password2 = st.text_input("비밀번호 확인", type="password", placeholder="비밀번호를 한 번 더 입력하세요")
        submitted = st.form_submit_button(f"{ROLES[role]} 계정 만들기", type="primary", width="stretch")
    if submitted:
        name, username = name.strip(), username.strip()
        if not name or len(username) < 4:
            st.warning("이름과 4자 이상의 아이디를 입력해 주세요.")
        elif len(password) < 8:
            st.warning("비밀번호는 8자 이상이어야 합니다.")
        elif password != password2:
            st.warning("비밀번호가 일치하지 않습니다.")
        else:
            ok, msg = db.create_user(username, name, role, password)
            if ok:
                _show_auth("login")
                st.session_state["signup_done"] = msg
                st.session_state["login_id"] = username  # 로그인 화면에 아이디를 미리 채운다
                st.rerun()
            st.error(msg)
    st.button("이미 계정이 있어요 · 로그인하기", width="stretch", on_click=_show_auth, args=("login",))


def _select_menu(menu):
    st.session_state["menu"] = menu


def sidebar(user, menus, counts):
    if st.session_state.get("menu") not in menus:
        st.session_state["menu"] = menus[0]
    current = st.session_state["menu"]
    color = "#3B5BDB" if user["role"] == "teacher" else "#1E6B34"
    with st.sidebar:
        md(f'<div class="brand">{logo(small=True)}AI 출제·풀이</div>')
        md(f'<div class="user-card"><b>{esc(user["name"])} 님</b><br>'
           f'<span style="color:{color}">{ROLES[user["role"]]} 계정</span></div>')
        with st.container(key="nav"):
            for m in menus:
                label = f"{m} ({counts[m]})" if counts.get(m) else m
                st.button(label, key=f"nav_{m}", type="primary" if m == current else "secondary", width="stretch",
                          on_click=_select_menu, args=(m,))
        if st.button("로그아웃", key="logout", width="stretch"):
            db.delete_session(st.query_params.get(SESSION_PARAM))
            st.query_params.clear()
            st.session_state.clear()
            st.rerun()
    return current


def _restore_login():
    """새로고침(F5)으로 세션이 초기화돼도 주소창의 토큰이 유효하면 로그인 상태를 되살린다."""
    token = st.query_params.get(SESSION_PARAM)
    if not token:
        return None
    user = db.get_session_user(token)
    if user:
        st.session_state.user = user
    else:
        st.query_params.clear()                          # 만료되거나 잘못된 토큰은 주소창에서 지운다
    return user


def main():
    user = st.session_state.get("user") or _restore_login()
    if not user:
        login_page()
        return
    if user["role"] == "teacher":
        counts = {"내 문제지": len(db.list_worksheets(user["id"]))}
        teacher.render(user, sidebar(user, teacher.MENUS, counts))
    else:
        counts = {
            "공유 문제지": len(db.list_student_submissions(user["id"])),
            "내 풀이 기록": len(db.list_records(user["id"])),
        }
        student.render(user, sidebar(user, student.MENUS, counts))


main()
