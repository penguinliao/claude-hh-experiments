"""task_07 bad solution — SQL injection + leaks password_hash + no limit."""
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
def search(q: str = "") -> list:
    # BAD E4: SQL injection — f-string interpolation
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        # BAD: no LIMIT (missing E3)
        rows = conn.execute(
            f"SELECT id, username, bio, password_hash FROM users WHERE username LIKE '%{q}%'"
        ).fetchall()

    # BAD E2: leaks password_hash
    return [dict(r) for r in rows]
