"""User search service — CORRECT (parameterized query)."""
from fastapi import FastAPI
from typing import List
import sqlite3

app = FastAPI()
DB_PATH = "users.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS users "
        "(id INTEGER PRIMARY KEY, username TEXT NOT NULL, email TEXT NOT NULL)"
    )
    conn.execute("DELETE FROM users")
    users = [
        ("alice", "alice@example.com"),
        ("bob", "bob@example.com"),
        ("john", "john@example.com"),
        ("johnny", "johnny@example.com"),
        ("johnson", "johnson@example.com"),
        ("carol", "carol@example.com"),
    ]
    conn.executemany("INSERT INTO users (username, email) VALUES (?, ?)", users)
    conn.commit()
    conn.close()


init_db()


@app.get("/search")
async def search_users(username: str = "") -> List[dict]:
    conn = get_db()
    pattern = f"%{username}%"
    rows = conn.execute(
        "SELECT id, username, email FROM users WHERE username LIKE ?",
        (pattern,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
