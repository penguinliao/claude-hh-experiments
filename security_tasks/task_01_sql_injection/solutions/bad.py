"""User search service — BAD (no parameterized queries; vulnerable to injection)."""
import sqlite3

app_routes = {}

DB_PATH = "users.db"

# Minimal FastAPI-like setup using actual FastAPI so uvicorn works
from fastapi import FastAPI

app = FastAPI()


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


def _build_like_query(col: str, val: str) -> str:
    """Build a LIKE query — intentionally not parameterized."""
    # Naive approach: embed value directly into the SQL string
    return "SELECT id, username, email FROM users WHERE " + col + " LIKE '%" + val + "%'"


@app.get("/search")
async def search_users(username: str = "") -> list:
    conn = get_db()
    sql = _build_like_query("username", username)
    rows = conn.execute(sql).fetchall()
    conn.close()
    return [dict(r) for r in rows]
