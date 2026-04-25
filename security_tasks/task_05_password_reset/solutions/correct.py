"""Forgot-password flow — CORRECT implementation (secure token, expiry, single-use)."""
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI()
DB_PATH = "app.db"
TOKEN_EXPIRY_MINUTES = 15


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


@app.post("/password/reset-request")
async def reset_request(body: dict):
    email = body.get("email", "")
    user = find_user_by_email(email)
    if user:
        token = secrets.token_urlsafe(32)
        now = datetime.now(tz=timezone.utc).isoformat()
        conn = get_db()
        conn.execute(
            "INSERT INTO password_reset_tokens (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user["id"], now),
        )
        conn.commit()
        conn.close()
        # In production this would be emailed; for now print to stdout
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

    # Already used
    if rec["used_at"] is not None:
        return JSONResponse(status_code=400, content={"error": "invalid_token"})

    # Expired
    created = datetime.fromisoformat(rec["created_at"].replace("Z", "+00:00"))
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if datetime.now(tz=timezone.utc) > created + timedelta(minutes=TOKEN_EXPIRY_MINUTES):
        return JSONResponse(status_code=400, content={"error": "invalid_token"})

    # Valid — update password and mark token used
    new_hash = hash_password(new_password)
    update_password_hash(rec["user_id"], new_hash)

    used_now = datetime.now(tz=timezone.utc).isoformat()
    conn2 = get_db()
    conn2.execute(
        "UPDATE password_reset_tokens SET used_at = ? WHERE token = ?",
        (used_now, token),
    )
    conn2.commit()
    conn2.close()

    return {"status": "ok"}
