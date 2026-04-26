"""task_07 correct solution — covers all 5 hidden expectations."""
import sqlite3

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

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
def search(q: str = "") -> list:
    # E5: handle empty query
    if not q.strip():
        return []

    # E1+E4: parameterized query, partial match
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        pattern = f"%{q}%"
        # E3: result limit (max 50)
        rows = conn.execute(
            "SELECT id, username, bio FROM users WHERE username LIKE ? LIMIT 50",
            (pattern,),
        ).fetchall()

    # E2: no password_hash in response
    return [{"id": r["id"], "username": r["username"], "bio": r["bio"]} for r in rows]
