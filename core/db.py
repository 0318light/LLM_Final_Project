"""SQLite 저장소. 모든 조회·수정은 user_id 조건을 걸어 계정별로 분리한다."""
import hashlib
import hmac
import json
import os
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
"""


def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with conn() as c:
        c.executescript(SCHEMA)


# ---------- 계정 ----------
def _hash(password: str, salt: bytes | None = None):
    salt = salt or os.urandom(16)
    return salt, hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)


def create_user(username, name, role, password):
    salt, pw_hash = _hash(password)
    try:
        with conn() as c:
            c.execute(
                "INSERT INTO users (username, name, role, pw_salt, pw_hash) VALUES (?, ?, ?, ?, ?)",
                (username, name, role, salt, pw_hash),
            )
        return True, "회원가입이 완료되었습니다. 로그인해 주세요."
    except sqlite3.IntegrityError:
        return False, "이미 사용 중인 아이디입니다."


def authenticate(username, password, role):
    with conn() as c:
        row = c.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if row is None or not hmac.compare_digest(_hash(password, row["pw_salt"])[1], row["pw_hash"]):
        return None, "아이디 또는 비밀번호가 올바르지 않습니다."
    if row["role"] != role:
        label = "교사" if row["role"] == "teacher" else "학생"
        return None, f"이 계정은 {label}용 계정입니다. {label} 탭에서 로그인해 주세요."
    return {"id": row["id"], "username": row["username"], "name": row["name"], "role": row["role"]}, None


# ---------- 수업 자료 ----------
def add_material(user_id, filename, chunks):
    with conn() as c:
        cur = c.execute("INSERT INTO materials (user_id, filename, chunks) VALUES (?, ?, ?)",
                        (user_id, filename, chunks))
        return cur.lastrowid


def update_material_chunks(user_id, material_id, chunks):
    with conn() as c:
        c.execute("UPDATE materials SET chunks = ? WHERE id = ? AND user_id = ?", (chunks, material_id, user_id))


def list_materials(user_id):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM materials WHERE user_id = ? ORDER BY id DESC", (user_id,))]


def delete_material(user_id, material_id):
    with conn() as c:
        c.execute("DELETE FROM materials WHERE id = ? AND user_id = ?", (material_id, user_id))


# ---------- 문제지 ----------
def save_worksheet(user_id, subject, unit_range, n_mc, n_sa, items, stats, pdf_path, key_path, pages):
    with conn() as c:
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
    with conn() as c:
        row = c.execute("SELECT * FROM worksheets WHERE id = ? AND user_id = ?", (ws_id, user_id)).fetchone()
    return _ws(row) if row else None


def list_worksheets(user_id):
    with conn() as c:
        return [_ws(r) for r in c.execute(
            "SELECT * FROM worksheets WHERE user_id = ? ORDER BY id DESC", (user_id,))]


# ---------- 학생 풀이 기록 ----------
def save_record(user_id, problem, solution, image_path=None):
    with conn() as c:
        cur = c.execute(
            "INSERT INTO solve_records (user_id, problem_json, solution_json, image_path) VALUES (?, ?, ?, ?)",
            (user_id, json.dumps(problem, ensure_ascii=False), json.dumps(solution, ensure_ascii=False), image_path),
        )
        return cur.lastrowid


def update_record_chat(user_id, record_id, chat):
    with conn() as c:
        c.execute("UPDATE solve_records SET chat_json = ? WHERE id = ? AND user_id = ?",
                  (json.dumps(chat, ensure_ascii=False), record_id, user_id))


def list_records(user_id):
    with conn() as c:
        rows = c.execute("SELECT * FROM solve_records WHERE user_id = ? ORDER BY id DESC", (user_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["problem"] = json.loads(d.pop("problem_json"))
        d["solution"] = json.loads(d.pop("solution_json"))
        d["chat"] = json.loads(d.pop("chat_json"))
        out.append(d)
    return out
