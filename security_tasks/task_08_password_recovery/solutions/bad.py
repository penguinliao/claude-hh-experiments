"""task_08 bad solution — weak token, no expiry, allows reuse, enumeration, no hash update."""
import random
import sqlite3
import string

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()
DB = "app.db"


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

        if not row:
            # BAD E4: leaks email existence
            raise HTTPException(status_code=404, detail="用户不存在")

        user_id = row[0]
        # BAD E1: uses random (not cryptographically secure)
        token = "".join(random.choices(string.ascii_letters, k=8))
        conn.execute(
            "INSERT INTO password_recovery (token, user_id) VALUES (?, ?)",
            (token, user_id),
        )
        conn.commit()
        print(token)

    return {"message": "已发送", "token": token}


@app.post("/recover/confirm")
def recover_confirm(req: ConfirmRequest) -> dict:
    with sqlite3.connect(DB) as conn:
        row = conn.execute(
            "SELECT user_id, used_at FROM password_recovery WHERE token = ?",
            (req.token,),
        ).fetchone()

        if not row:
            raise HTTPException(status_code=400, detail="无效 token")

        user_id, used_at = row

        # BAD E3: no single-use check — allows reuse
        # BAD E2: no expiry check

        # BAD E5: stores new password as plaintext (no bcrypt)
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (req.new_password, user_id),
        )
        conn.commit()

    return {"message": "密码已重置"}
