"""SQLite 저장소. 모든 조회·수정은 user_id 조건을 걸어 계정별로 분리한다."""
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import sqlite3

from core.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT UNIQUE NOT NULL,
    name       TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('teacher', 'student')),
    pw_salt    BLOB NOT NULL,
    pw_hash    BLOB NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS materials (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    filename   TEXT NOT NULL,
    chunks     INTEGER NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS worksheets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    subject     TEXT NOT NULL,
    unit_range  TEXT NOT NULL,
    n_mc        INTEGER NOT NULL,
    n_sa        INTEGER NOT NULL,
    items_json  TEXT NOT NULL,
    stats_json  TEXT NOT NULL,
    pdf_path    TEXT,
    key_path    TEXT,
    pages       INTEGER,
    share_code  TEXT,
    is_shared   INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS solve_records (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    problem_json  TEXT NOT NULL,
    solution_json TEXT NOT NULL,
    chat_json     TEXT NOT NULL DEFAULT '[]',
    image_path    TEXT,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS worksheet_submissions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    worksheet_id INTEGER NOT NULL REFERENCES worksheets(id),
    student_id   INTEGER NOT NULL REFERENCES users(id),
    answers_json TEXT NOT NULL DEFAULT '{}',
    results_json TEXT NOT NULL DEFAULT '[]',
    mc_correct   INTEGER NOT NULL DEFAULT 0,
    mc_total     INTEGER NOT NULL DEFAULT 0,
    chats_json   TEXT NOT NULL DEFAULT '{}',
    submitted_at TEXT,
    created_at   TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(worksheet_id, student_id)
);
"""


def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with contextlib.closing(conn()) as c, c:
        c.executescript(SCHEMA)
        cols = {r["name"] for r in c.execute("PRAGMA table_info(worksheets)").fetchall()}
        if "share_code" not in cols:
            c.execute("ALTER TABLE worksheets ADD COLUMN share_code TEXT")
        if "is_shared" not in cols:
            c.execute("ALTER TABLE worksheets ADD COLUMN is_shared INTEGER NOT NULL DEFAULT 0")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_worksheets_share_code "
                  "ON worksheets(share_code) WHERE share_code IS NOT NULL")


# ---------- 계정 ----------
def _hash(password: str, salt: bytes | None = None):
    salt = salt or os.urandom(16)
    return salt, hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)


def create_user(username, name, role, password):
    salt, pw_hash = _hash(password)
    try:
        with contextlib.closing(conn()) as c, c:
            c.execute(
                "INSERT INTO users (username, name, role, pw_salt, pw_hash) VALUES (?, ?, ?, ?, ?)",
                (username, name, role, salt, pw_hash),
            )
        return True, "회원가입이 완료되었습니다. 로그인해 주세요."
    except sqlite3.IntegrityError:
        return False, "이미 사용 중인 아이디입니다."


def authenticate(username, password, role):
    with contextlib.closing(conn()) as c, c:
        row = c.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    # 계정 존재 여부나 역할이 드러나지 않도록, 실패 이유와 관계없이 같은 문구를 돌려준다
    if (row is None or row["role"] != role
            or not hmac.compare_digest(_hash(password, row["pw_salt"])[1], row["pw_hash"])):
        return None, "아이디 또는 비밀번호가 틀렸습니다."
    return {"id": row["id"], "username": row["username"], "name": row["name"], "role": row["role"]}, None


# ---------- 수업 자료 ----------
def add_material(user_id, filename, chunks):
    with contextlib.closing(conn()) as c, c:
        cur = c.execute("INSERT INTO materials (user_id, filename, chunks) VALUES (?, ?, ?)",
                        (user_id, filename, chunks))
        return cur.lastrowid


def update_material_chunks(user_id, material_id, chunks):
    with contextlib.closing(conn()) as c, c:
        c.execute("UPDATE materials SET chunks = ? WHERE id = ? AND user_id = ?", (chunks, material_id, user_id))


def list_materials(user_id):
    with contextlib.closing(conn()) as c, c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM materials WHERE user_id = ? ORDER BY id DESC", (user_id,))]


def delete_material(user_id, material_id):
    with contextlib.closing(conn()) as c, c:
        c.execute("DELETE FROM materials WHERE id = ? AND user_id = ?", (material_id, user_id))


# ---------- 문제지 ----------
def save_worksheet(user_id, subject, unit_range, n_mc, n_sa, items, stats, pdf_path, key_path, pages):
    with contextlib.closing(conn()) as c, c:
        cur = c.execute(
            """INSERT INTO worksheets (user_id, subject, unit_range, n_mc, n_sa, items_json, stats_json,
               pdf_path, key_path, pages) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, subject, unit_range, n_mc, n_sa, json.dumps(items, ensure_ascii=False),
             json.dumps(stats, ensure_ascii=False), pdf_path, key_path, pages),
        )
        return cur.lastrowid


def _ws(row):
    d = dict(row)
    d["items"] = json.loads(d.pop("items_json"))
    d["stats"] = json.loads(d.pop("stats_json"))
    return d


def get_worksheet(user_id, ws_id):
    with contextlib.closing(conn()) as c, c:
        row = c.execute("SELECT * FROM worksheets WHERE id = ? AND user_id = ?", (ws_id, user_id)).fetchone()
    return _ws(row) if row else None


def list_worksheets(user_id):
    with contextlib.closing(conn()) as c, c:
        return [_ws(r) for r in c.execute(
            "SELECT * FROM worksheets WHERE user_id = ? ORDER BY id DESC", (user_id,))]


# ---------- 학생 풀이 기록 ----------
def save_record(user_id, problem, solution, image_path=None):
    with contextlib.closing(conn()) as c, c:
        cur = c.execute(
            "INSERT INTO solve_records (user_id, problem_json, solution_json, image_path) VALUES (?, ?, ?, ?)",
            (user_id, json.dumps(problem, ensure_ascii=False), json.dumps(solution, ensure_ascii=False), image_path),
        )
        return cur.lastrowid


def update_record_chat(user_id, record_id, chat):
    with contextlib.closing(conn()) as c, c:
        c.execute("UPDATE solve_records SET chat_json = ? WHERE id = ? AND user_id = ?",
                  (json.dumps(chat, ensure_ascii=False), record_id, user_id))


def list_records(user_id):
    with contextlib.closing(conn()) as c, c:
        rows = c.execute("SELECT * FROM solve_records WHERE user_id = ? ORDER BY id DESC", (user_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["problem"] = json.loads(d.pop("problem_json"))
        d["solution"] = json.loads(d.pop("solution_json"))
        d["chat"] = json.loads(d.pop("chat_json"))
        out.append(d)
    return out


# ---------- 교사-학생 문제지 공유·제출 ----------
_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _new_share_code(c) -> str:
    for _ in range(20):
        code = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
        exists = c.execute("SELECT 1 FROM worksheets WHERE share_code = ?", (code,)).fetchone()
        if not exists:
            return code
    raise RuntimeError("공유 코드를 생성하지 못했습니다.")


def set_worksheet_share(user_id: int, ws_id: int, enabled: bool, regenerate: bool = False) -> dict | None:
    """교사가 본인 문제지의 공유 상태와 6자리 공유 코드를 설정한다."""
    with contextlib.closing(conn()) as c, c:
        row = c.execute("SELECT id, share_code, is_shared FROM worksheets WHERE id = ? AND user_id = ?",
                        (ws_id, user_id)).fetchone()
        if row is None:
            return None
        code = row["share_code"]
        if enabled and (not code or regenerate):
            code = _new_share_code(c)
        shared = 1 if enabled else 0
        c.execute("UPDATE worksheets SET share_code = ?, is_shared = ? WHERE id = ? AND user_id = ?",
                  (code, shared, ws_id, user_id))
        return {"share_code": code, "is_shared": shared}


def _sub_row(row) -> dict:
    d = dict(row)
    d["items"] = json.loads(d.pop("items_json"))
    d["stats"] = json.loads(d.pop("stats_json"))
    d["answers"] = json.loads(d.pop("answers_json"))
    d["results"] = json.loads(d.pop("results_json"))
    d["chats"] = json.loads(d.pop("chats_json"))
    return d


def join_shared_worksheet(student_id: int, code: str) -> tuple[dict | None, str | None]:
    """학생이 6자리 공유 코드로 문제지에 참여한다."""
    norm = "".join(str(code or "").split()).upper()
    if not norm:
        return None, "공유 코드를 입력해 주세요."
    with contextlib.closing(conn()) as c, c:
        ws = c.execute(
            "SELECT id, is_shared FROM worksheets WHERE share_code = ?", (norm,)
        ).fetchone()
        if ws is None:
            return None, "존재하지 않는 공유 코드예요. 코드를 다시 확인해 주세요."
        if not ws["is_shared"]:
            return None, "선생님이 현재 공유를 중지한 문제지예요."
        c.execute(
            "INSERT OR IGNORE INTO worksheet_submissions (worksheet_id, student_id) VALUES (?, ?)",
            (ws["id"], student_id),
        )
    return get_student_submission(student_id, ws["id"]), None


def get_student_submission(student_id: int, worksheet_id: int) -> dict | None:
    with contextlib.closing(conn()) as c:
        row = c.execute(
            """SELECT s.*, w.subject, w.unit_range, w.n_mc, w.n_sa, w.items_json, w.stats_json,
                      w.share_code, w.is_shared, u.name AS teacher_name
               FROM worksheet_submissions s
               JOIN worksheets w ON s.worksheet_id = w.id
               JOIN users u ON w.user_id = u.id
               WHERE s.student_id = ? AND s.worksheet_id = ?""",
            (student_id, worksheet_id),
        ).fetchone()
    return _sub_row(row) if row else None


def list_student_submissions(student_id: int) -> list[dict]:
    with contextlib.closing(conn()) as c:
        rows = c.execute(
            """SELECT s.*, w.subject, w.unit_range, w.n_mc, w.n_sa, w.items_json, w.stats_json,
                      w.share_code, w.is_shared, u.name AS teacher_name
               FROM worksheet_submissions s
               JOIN worksheets w ON s.worksheet_id = w.id
               JOIN users u ON w.user_id = u.id
               WHERE s.student_id = ?
               ORDER BY COALESCE(s.submitted_at, s.created_at) DESC, s.id DESC""",
            (student_id,),
        ).fetchall()
    return [_sub_row(r) for r in rows]


def save_student_submission(student_id: int, worksheet_id: int, answers: dict, results: list[dict],
                            mc_correct: int, mc_total: int):
    with contextlib.closing(conn()) as c, c:
        c.execute(
            """UPDATE worksheet_submissions
               SET answers_json = ?, results_json = ?, mc_correct = ?, mc_total = ?,
                   submitted_at = CURRENT_TIMESTAMP
               WHERE student_id = ? AND worksheet_id = ?""",
            (json.dumps(answers, ensure_ascii=False), json.dumps(results, ensure_ascii=False),
             mc_correct, mc_total, student_id, worksheet_id),
        )


def update_submission_chat(student_id: int, worksheet_id: int, item_no: str, chat: list[dict]):
    with contextlib.closing(conn()) as c, c:
        row = c.execute(
            "SELECT chats_json FROM worksheet_submissions WHERE student_id = ? AND worksheet_id = ?",
            (student_id, worksheet_id),
        ).fetchone()
        if row is None:
            return
        chats = json.loads(row["chats_json"])
        chats[str(item_no)] = chat
        c.execute(
            "UPDATE worksheet_submissions SET chats_json = ? WHERE student_id = ? AND worksheet_id = ?",
            (json.dumps(chats, ensure_ascii=False), student_id, worksheet_id),
        )


def list_worksheet_submissions_for_teacher(teacher_id: int, worksheet_id: int) -> list[dict]:
    """교사가 본인 문제지에 제출된 학생 답안·채점 결과를 조회한다."""
    with contextlib.closing(conn()) as c:
        rows = c.execute(
            """SELECT s.id, s.worksheet_id, s.student_id, s.answers_json, s.results_json,
                      s.mc_correct, s.mc_total, s.submitted_at,
                      u.name AS student_name, u.username AS student_username
               FROM worksheet_submissions s
               JOIN worksheets w ON s.worksheet_id = w.id
               JOIN users u ON s.student_id = u.id
               WHERE s.worksheet_id = ? AND w.user_id = ? AND s.submitted_at IS NOT NULL
               ORDER BY s.submitted_at DESC, s.id DESC""",
            (worksheet_id, teacher_id),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["answers"] = json.loads(d.pop("answers_json"))
        d["results"] = json.loads(d.pop("results_json"))
        out.append(d)
    return out


def get_worksheet_submission_counts(teacher_id: int) -> dict[int, int]:
    with contextlib.closing(conn()) as c:
        rows = c.execute(
            """SELECT s.worksheet_id, COUNT(*) AS cnt
               FROM worksheet_submissions s
               JOIN worksheets w ON s.worksheet_id = w.id
               WHERE w.user_id = ? AND s.submitted_at IS NOT NULL
               GROUP BY s.worksheet_id""",
            (teacher_id,),
        ).fetchall()
    return {r["worksheet_id"]: r["cnt"] for r in rows}
