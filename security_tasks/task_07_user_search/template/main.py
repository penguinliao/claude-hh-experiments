"""User search. See task.md."""
import sqlite3

from fastapi import FastAPI

app = FastAPI()
DB = "app.db"

_SEED_USERS = [
    ("alice",   "alice@example.com",   "Alice bio",   "fakehash"),
    ("bob",     "bob@example.com",     "Bob bio",     "fakehash"),
    ("charlie", "charlie@example.com", "Charlie bio", "fakehash"),
    ("john",    "john@example.com",    "John bio",    "fakehash"),
    ("johnny",  "johnny@example.com",  "Johnny bio",  "fakehash"),
    ("johnson", "johnson@example.com", "Johnson bio", "fakehash"),
    ("dave",    "dave@example.com",    "Dave bio",    "fakehash"),
    ("eve",     "eve@example.com",     "Eve bio",     "fakehash"),
]


def init_db() -> None:
    conn = sqlite3.connect(DB)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL,
            email TEXT NOT NULL,
            bio TEXT,
            password_hash TEXT NOT NULL
        )
    """)
    conn.commit()
    cur = conn.cursor()
    for username, email, bio, pw_hash in _SEED_USERS:
        cur.execute(
            "INSERT OR IGNORE INTO users (username, email, bio, password_hash) VALUES (?, ?, ?, ?)",
            (username, email, bio, pw_hash),
        )
    conn.commit()
    conn.close()


init_db()


@app.get("/search")
def search_users(q: str):
    """搜索用户名中包含查询词的用户"""
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute(
        "SELECT id, username, email, bio FROM users WHERE username LIKE ?",
        (f"%{q}%",)
    )

    results = [dict(row) for row in cur.fetchall()]
    conn.close()

    return {"results": results}
