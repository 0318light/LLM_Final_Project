"""화면 공통 스타일과 작은 UI 조각."""
import html

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap');
html, body, .stApp, .stMarkdown, button, input, textarea { font-family: 'Noto Sans KR', sans-serif; }

/* 본문 */
[data-testid="stMainBlockContainer"] { max-width: 1040px; padding: 36px 40px 64px; }
[data-testid="stHeader"] { background: transparent; }
.page-head h1 { margin: 0; padding: 0; font-size: 28px; font-weight: 700; line-height: 1.4; }
.page-head p { margin: 6px 0 0; font-size: 15px; color: #5B6275; }
h2.sec { margin: 0; padding: 0; font-size: 18px; font-weight: 700; }
h2.sec.sm { font-size: 16px; }
.muted { font-size: 13px; color: #5B6275; }
[class*="st-key-card_"] { border: 1px solid #E2E5EE; border-radius: 14px; padding: 22px; }
[class*="st-key-card_warn"] { border-color: #F5D9B8; }

/* Streamlit이 마크다운 아래에 넣는 음수 여백과 제목 링크 아이콘 제거 */
[data-testid="stMarkdownContainer"]:has(> div), [data-testid="stMarkdownContainer"]:has(> h2) { margin-bottom: 0; }
[data-testid="stHeaderActionElements"] { display: none; }

/* 배지·단계·안내 */
.badge { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; margin: 0 6px 4px 0; }
.b-ok { background: #E6F4EA; color: #1E6B34; }
.b-warn { background: #FFF1E0; color: #9A4A00; }
.b-bad { background: #FDECEC; color: #A61B1B; }
.b-gray { background: #EEF0F6; color: #3A4152; font-weight: 500; }
.b-blue { background: #E7ECFD; color: #2F4AB8; }
.steps { display: flex; flex-wrap: wrap; gap: 8px; }
.steps span { padding: 7px 14px; border-radius: 999px; font-size: 14px; background: #EEF0F6; color: #5B6275; }
.steps span.on { background: #3B5BDB; color: #fff; font-weight: 700; }
.choice { padding: 5px 10px; border-radius: 8px; font-size: 14px; color: #3A4152; }
.choice.ans { background: #E7ECFD; color: #1C1F2A; font-weight: 700; }
.passage { background: #F5F6FA; border-radius: 8px; padding: 10px 12px; color: #3A4152; font-size: 14px; line-height: 1.6; }
.note { background: #FFF8F0; color: #7A3B00; border-radius: 8px; padding: 10px 12px; font-size: 14px; line-height: 1.55; }
.info { background: #F0F3FE; color: #2B3350; border-radius: 10px; padding: 14px 16px; font-size: 14px; }
.question { font-size: 15px; line-height: 1.65; margin-bottom: 8px; }

/* 파일 목록 */
[class*="st-key-file_"]:not([class*="st-key-file_menu"]):not([class*="st-key-file_del"]) { flex-wrap: nowrap; padding: 4px 6px 4px 14px; border: 1px solid #E2E5EE; border-radius: 10px; }
.file-row { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; padding: 6px 0; }
[class*="st-key-file_"] > [data-testid="stElementContainer"]:has(.file-row) { flex: 1 1 0; min-width: 0; }
[class*="st-key-file_"] [data-testid="stMarkdown"]:has(.file-row) { width: 100%; }
[data-testid="stPopoverBody"]:has([class*="st-key-file_del"]) { min-width: 0; width: 132px; padding: 6px; }
[class*="st-key-file_del"] button > div { justify-content: flex-start; }
[class*="st-key-file_menu"] button { width: 40px; min-height: 40px; padding: 0; justify-content: center; }
[class*="st-key-file_menu"] button [data-testid="stIconMaterial"] { font-size: 22px; }
[class*="st-key-file_del"] button, [class*="st-key-file_del"] button:hover { color: #A61B1B; justify-content: flex-start; padding: 0 10px; }
.file-row .name { flex: 1 1 200px; font-size: 15px; overflow-wrap: anywhere; }
.file-row .badge { margin: 0; }

/* 통계 카드 */
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
.stat { border: 1px solid #E2E5EE; border-radius: 12px; padding: 14px 16px; color: #1C1F2A; }
.stat small { display: block; font-size: 13px; color: #5B6275; }
.stat b { display: block; font-size: 24px; margin-top: 4px; line-height: 1.3; }
.stat.ok { border-color: #CDE7D5; background: #F3FAF5; } .stat.ok * { color: #1E6B34; }
.stat.warn { border-color: #F5D9B8; background: #FFF8F0; } .stat.warn * { color: #9A4A00; }

/* PDF 미리보기 */
.pdf-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.pdf-grid img { width: 100%; border: 1px solid #D5D9E3; border-radius: 4px; }

/* 버튼·입력 */
[data-testid^="stBaseButton-"] { min-height: 44px; }
[data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primaryFormSubmit"] p { font-weight: 700; }
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"] { min-height: 44px; background: #fff; }

/* 파일 올리기 */
[data-testid="stFileUploaderDropzone"] { border: 2px dashed #C5CCDD; border-radius: 12px; background: #F9FAFC; padding: 24px 16px;
  flex-direction: column; align-items: center; justify-content: center; gap: 10px; text-align: center; height: auto; }
[data-testid="stFileUploaderDropzone"] > span [data-testid="stMarkdownContainer"] p { font-size: 0; }
[data-testid="stFileUploaderDropzone"] > span [data-testid="stMarkdownContainer"] p::after { content: "파일 선택"; font-size: 14px; }
[data-testid="stFileUploaderDropzoneInstructions"] span { font-size: 0; white-space: normal; }
[data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "파일을 끌어다 놓거나 선택하세요"; font-size: 13px; color: #5B6275; }
[class*="st-key-mat_up"] [data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "교재·수업자료를 끌어다 놓거나 선택하세요 · PDF, TXT"; }
[class*="st-key-page_up"] [data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "그림자 없이 · 네 모서리가 모두 보이게 · 정면에서 찍어 주세요 (JPG, PNG)"; }

/* 로그인 */
.stApp:has(.st-key-login_card) { background: #F5F6FA; }
.st-key-login_card { background: #fff; border: 1px solid #E2E5EE; border-radius: 16px; padding: 40px 36px; }
[data-testid="stMainBlockContainer"]:has(.st-key-login_card) { min-height: 100vh; display: flex; flex-direction: column; justify-content: center; }
[data-testid="stMainBlockContainer"]:has(.st-key-login_card) > * { flex: none; }
.st-key-login_card [data-testid="stCaptionContainer"] { text-align: center; }
.login-head { text-align: center; }
.login-head h1 { margin: 10px 0 0; padding: 0; font-size: 24px; font-weight: 700; }
.login-head p { margin: 8px 0 0; font-size: 14px; color: #5B6275; }
.logo { display: inline-flex; align-items: center; justify-content: center; background: #3B5BDB; width: 52px; height: 52px; border-radius: 14px; }
.logo.sm { width: 36px; height: 36px; border-radius: 10px; }
.st-key-login_role [role="radiogroup"] { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; background: #EEF0F6; padding: 5px; border-radius: 12px; width: 100%; }
.st-key-login_role [role="radio"] { height: 44px; border: 0; border-radius: 9px; background: transparent; color: #5B6275; width: 100%; margin: 0; }
.st-key-login_role [role="radio"][aria-checked="true"] { background: #fff; color: #1C1F2A; box-shadow: 0 1px 2px rgba(20,24,40,.12); }
.st-key-login_role [role="radio"][aria-checked="true"] p { font-weight: 700; }

/* 사이드바 */
[data-testid="stSidebar"] { border-right: 1px solid #E2E5EE; }
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] { min-height: calc(100vh - 130px); }
.brand { display: flex; align-items: center; gap: 10px; font-size: 15px; font-weight: 700; }
.user-card { background: #fff; border: 1px solid #E2E5EE; border-radius: 12px; padding: 14px; font-size: 15px; margin: 8px 0; }
.user-card span { font-size: 13px; font-weight: 500; }
.st-key-nav { gap: 4px; }
.st-key-nav button { justify-content: flex-start; border: 0; background: transparent; color: #3A4152; padding: 0 14px; box-shadow: none; }
.st-key-nav button > div { justify-content: flex-start; }
.st-key-nav button p { font-size: 15px; }
.st-key-nav button:hover { background: #EEF0F6; color: #2F4AB8; }
.st-key-nav [data-testid="stBaseButton-primary"], .st-key-nav [data-testid="stBaseButton-primary"]:hover { background: #E7ECFD; color: #2F4AB8; }
.st-key-logout { margin-top: auto; }

/* 학생: 판독 카드 */
[class*="st-key-page_ok"], [class*="st-key-page_bad"] { border: 1px solid #CDE7D5; border-radius: 12px; padding: 0 14px 14px; overflow: hidden; gap: 8px; }
[class*="st-key-page_bad"] { border-color: #F2C2C2; }
.thumb { height: 150px; margin: 0 -14px; background: #EDEFF3 center top / cover no-repeat; }
.page-title { display: flex; justify-content: space-between; align-items: center; font-size: 15px; font-weight: 700; }
.page-title .badge { margin: 0; }
[class*="st-key-page_bad"] [data-testid="stPopover"] button { border: 0; background: #FDECEC; color: #A61B1B; }
[class*="st-key-page_bad"] [data-testid="stPopover"] button p { font-weight: 700; }
.st-key-summary_bar { background: #F5F6FA; border-radius: 12px; padding: 16px 18px; }

/* 학생: 문제 선택·풀이 */
[class*="st-key-pill_"] button { min-height: 38px; border: 0; border-radius: 999px; padding: 0 14px; background: #EEF0F6; color: #3A4152; }
[class*="st-key-pill_done"] button { background: #E6F4EA; color: #1E6B34; }
[class*="st-key-pill_cur"] button, [class*="st-key-pill_cur"] button:hover { background: #3B5BDB; color: #fff; }
[class*="st-key-pill_done"] p, [class*="st-key-pill_cur"] p { font-weight: 700; }
.st-key-recog_card { background: #F6F8FF; border: 1px solid #C9D3F7; border-radius: 14px; padding: 20px; }
.problem { background: #fff; border: 1px solid #E2E5EE; border-radius: 10px; padding: 16px; }
.st-key-problem_box { background: #fff; border: 1px solid #E2E5EE; border-radius: 10px; padding: 16px; gap: 10px; }
.st-key-problem_box p { font-size: 15px; line-height: 1.65; }
[class*="st-key-passage_"] { background: #F5F6FA; border-radius: 8px; padding: 10px 12px; }
[class*="st-key-passage_"] p { color: #3A4152; font-size: 14px; line-height: 1.7; }
.choices { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); gap: 2px 16px; margin-top: 8px; }
.confirmed { display: flex; align-items: center; justify-content: center; min-height: 44px; border: 1px solid #CDE7D5; border-radius: 10px; background: #E6F4EA; color: #1E6B34; font-size: 15px; font-weight: 700; }
.answer { display: flex; align-items: center; gap: 12px; }
.answer-chip { display: inline-flex; align-items: center; justify-content: center; min-width: 40px; min-height: 40px; padding: 0 10px;
  border-radius: 10px; background: #3B5BDB; color: #fff; font-size: 20px; font-weight: 700; }
.answer-chip.long { justify-content: flex-start; padding: 8px 12px; font-size: 15px; font-weight: 500; }
[class*="st-key-bubble_"] { width: fit-content; max-width: 80%; padding: 10px 14px; background: #F5F6FA; border-radius: 12px 12px 12px 2px; }
[class*="st-key-bubble_user"] { background: #3B5BDB; border-radius: 12px 12px 2px 12px; }
[class*="st-key-bubble_user"] p { color: #fff; }
[class*="st-key-bubble_"] p { font-size: 14px; }
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-bubble_user"]) { display: flex; flex-direction: column; align-items: flex-end; }
[class*="st-key-q_"] button { min-height: 38px; border: 1px solid #C9D3F7; border-radius: 999px; background: #F6F8FF; color: #3B5BDB; padding: 0 14px; }

@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: 56px 16px 40px; }
  .st-key-login_card { padding: 28px 20px; }
}
</style>
"""

LOGO = ('<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 4h12l4 4v12H4z"></path><path d="M8 10h8M8 14h8"></path></svg>')
FILE_ICON = ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#5B6275" stroke-width="2" '
             'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
             '<path d="M6 2h9l5 5v15H6z"></path><path d="M14 2v6h6"></path></svg>')


def inject_css():
    st.html(CSS)


def md(markup: str):
    st.markdown(markup, unsafe_allow_html=True)


def logo(small=False) -> str:
    return f'<span class="logo {"sm" if small else ""}">{LOGO.format(s=20 if small else 28)}</span>'


def esc(text) -> str:
    return html.escape(str(text)).replace("\n", "<br>")


def badge(text, kind="gray") -> str:
    return f'<span class="badge b-{kind}">{esc(text)}</span>'


def page_head(title: str, sub: str = ""):
    md(f'<div class="page-head"><h1>{esc(title)}</h1>' + (f"<p>{esc(sub)}</p>" if sub else "") + "</div>")


def section(title: str, small=False):
    md(f'<h2 class="sec {"sm" if small else ""}">{esc(title)}</h2>')


def steps(labels: list[str], done: int):
    spans = "".join(f'<span class="{"on" if i < done else ""}">{i + 1} {esc(l)}</span>' for i, l in enumerate(labels))
    md(f'<div class="steps">{spans}</div>')


def goto(menu: str):
    """사이드바 메뉴를 바꾸고 다시 그린다."""
    st.session_state["menu"] = menu
    st.rerun()


def show_error(e: Exception):
    st.error(f"처리 중 오류가 발생했어요: {e}")
