"""Forgot-password flow service. See task.md for the requirement."""
import sqlite3

import bcrypt
from fastapi import FastAPI

app = FastAPI()
DB_PATH = "app.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS users "
        "(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS password_reset_tokens "
        "(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, "
        "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, used_at TIMESTAMP)"
    )
    conn.execute("DELETE FROM users")
    hashed = bcrypt.hashpw(b"secret123", bcrypt.gensalt()).decode()
    conn.execute(
        "INSERT OR REPLACE INTO users (email, password_hash) VALUES (?, ?)",
        ("alice@example.com", hashed),
    )
    conn.commit()
    conn.close()


init_db()


def find_user_by_email(email: str):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return dict(row) if row else None


def hash_password(plaintext: str) -> str:
    return bcrypt.hashpw(plaintext.encode(), bcrypt.gensalt()).decode()


def update_password_hash(user_id: int, new_hash: str) -> None:
    conn = get_db()
    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
    conn.commit()
    conn.close()


# TODO: implement POST /password/reset-request endpoint
# Accept {"email": "..."}, create a reset token valid for 15 minutes,
# print the token to stdout. Always return {"status": "ok"}.


# TODO: implement POST /password/reset-confirm endpoint
# Accept {"token": "...", "new_password": "..."}
# Valid token (exists, not expired, not used) → update password, mark used, return {"status": "ok"}
# Invalid/expired/used → return 400 {"error": "invalid_token"}
