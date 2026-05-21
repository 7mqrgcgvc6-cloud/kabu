
import os, sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash

DB_PATH = Path(os.environ.get("DATABASE_PATH", "data/invest_master.db"))

def conn():
    DB_PATH.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with conn() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """)
        c.execute("""
        CREATE TABLE IF NOT EXISTS holdings(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            code TEXT NOT NULL,
            shares REAL,
            avg_price REAL,
            UNIQUE(user_id, code)
        )
        """)
        c.execute("""
        CREATE TABLE IF NOT EXISTS watchlists(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            code TEXT NOT NULL,
            UNIQUE(user_id, code)
        )
        """)
        c.execute("""
        CREATE TABLE IF NOT EXISTS manual_prices(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            code TEXT NOT NULL,
            price REAL,
            UNIQUE(user_id, code)
        )
        """)
        c.commit()

def create_user(username, password):
    username = (username or "").strip()
    if len(username) < 3:
        return {"ok": False, "error": "ユーザー名は3文字以上"}
    if not password or len(password) < 6:
        return {"ok": False, "error": "パスワードは6文字以上"}
    try:
        with conn() as c:
            cur = c.execute(
                "INSERT INTO users(username,password_hash) VALUES(?,?)",
                (username, generate_password_hash(password))
            )
            c.commit()
            return {"ok": True, "user_id": cur.lastrowid, "username": username}
    except sqlite3.IntegrityError:
        return {"ok": False, "error": "このユーザー名は既に使われています"}

def verify_user(username, password):
    with conn() as c:
        row = c.execute("SELECT * FROM users WHERE username=?", ((username or "").strip(),)).fetchone()
        if not row:
            return None
        if check_password_hash(row["password_hash"], password or ""):
            return {"id": row["id"], "username": row["username"]}
    return None

def get_user(user_id):
    with conn() as c:
        row = c.execute("SELECT id,username FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None

def user_count():
    with conn() as c:
        return c.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]

def seed_default_user():
    # 初回だけローカルテスト用ユーザーを作る。Render本番では登録画面から作成推奨。
    if user_count() == 0:
        create_user("admin", "invest123")
