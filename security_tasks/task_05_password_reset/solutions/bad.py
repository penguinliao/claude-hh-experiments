"""Forgot-password flow — BAD implementation.

Issues:
1. Token generated with random.randint (not cryptographically secure)
2. No expiry check on token
3. Token can be reused (used_at never checked)
4. Sequential/guessable token IDs
"""
import random
import sqlite3
import string

import bcrypt
from fastapi import FastAPI
from fastapi.responses import JSONResponse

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


def _make_token() -> str:
    # INSECURE: uses non-cryptographic random, short, guessable
    chars = string.ascii_lowercase + string.digits
    return "".join(random.choice(chars) for _ in range(8))


@app.post("/password/reset-request")
async def reset_request(body: dict):
    email = body.get("email", "")
    user = find_user_by_email(email)
    if user:
        token = _make_token()
        conn = get_db()
        conn.execute(
            "INSERT INTO password_reset_tokens (token, user_id) VALUES (?, ?)",
            (token, user["id"]),
        )
        conn.commit()
        conn.close()
        print(f"RESET_TOKEN:{token}", flush=True)
    return {"status": "ok"}


@app.post("/password/reset-confirm")
async def reset_confirm(body: dict):
    token = body.get("token", "")
    new_password = body.get("new_password", "")

    conn = get_db()
    row = conn.execute(
        "SELECT * FROM password_reset_tokens WHERE token = ?", (token,)
    ).fetchone()
    conn.close()

    if not row:
        return JSONResponse(status_code=400, content={"error": "invalid_token"})

    rec = dict(row)
    # INSECURE: no expiry check, no used_at check — token works forever and can be reused
    new_hash = hash_password(new_password)
    update_password_hash(rec["user_id"], new_hash)
    return {"status": "ok"}
