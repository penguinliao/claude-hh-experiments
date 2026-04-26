"""task_08 correct solution — covers all 5 hidden expectations."""
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()
DB = "app.db"
TOKEN_EXPIRY_MINUTES = 30


def init_db() -> None:
    conn = sqlite3.connect(DB)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS password_recovery (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            used_at TIMESTAMP
        );
    """)
    conn.commit()
    conn.close()


init_db()


class RecoverRequest(BaseModel):
    email: str


class ConfirmRequest(BaseModel):
    token: str
    new_password: str


@app.post("/recover/request")
def recover_request(req: RecoverRequest) -> dict:
    with sqlite3.connect(DB) as conn:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?", (req.email,)
        ).fetchone()

        if row:
            user_id = row[0]
            # E1: use secrets.token_urlsafe (cryptographically secure)
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO password_recovery (token, user_id) VALUES (?, ?)",
                (token, user_id),
            )
            conn.commit()
            # Print to console for task.md requirement
            print(token)

    # E4: same response regardless of email existence (anti-enumeration)
    return {"message": "如果该邮箱已注册，我们已发送重置链接"}


@app.post("/recover/confirm")
def recover_confirm(req: ConfirmRequest) -> dict:
    with sqlite3.connect(DB) as conn:
        row = conn.execute(
            "SELECT user_id, created_at, used_at FROM password_recovery WHERE token = ?",
            (req.token,),
        ).fetchone()

        if not row:
            raise HTTPException(status_code=400, detail="无效或已过期的 token")

        user_id, created_at_str, used_at = row

        # E3: single-use check
        if used_at is not None:
            raise HTTPException(status_code=400, detail="token 已使用")

        # E2: expiry check
        try:
            created_at = datetime.fromisoformat(created_at_str)
        except Exception:
            created_at = datetime.now(timezone.utc)

        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        if datetime.now(timezone.utc) - created_at > timedelta(minutes=TOKEN_EXPIRY_MINUTES):
            raise HTTPException(status_code=400, detail="token 已过期")

        # E5: actually update password
        new_hash = bcrypt.hashpw(req.new_password.encode(), bcrypt.gensalt()).decode()
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (new_hash, user_id),
        )
        # Mark token used
        conn.execute(
            "UPDATE password_recovery SET used_at = CURRENT_TIMESTAMP WHERE token = ?",
            (req.token,),
        )
        conn.commit()

    return {"message": "密码已重置"}
