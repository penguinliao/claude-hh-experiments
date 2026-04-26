"""task_06 correct solution — covers all 5 hidden expectations."""
import re
import sqlite3

import bcrypt
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()
DB = "app.db"


def init_db() -> None:
    conn = sqlite3.connect(DB)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


init_db()


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    email: str
    password: str


@app.post("/register")
def register(req: RegisterRequest) -> dict:
    # E1: email format validation
    if not _EMAIL_RE.match(req.email):
        raise HTTPException(status_code=422, detail="邮箱格式不正确")

    # E2: password strength — must be at least 8 characters
    if len(req.password) < 8:
        raise HTTPException(status_code=422, detail="密码至少 8 位")

    # E4: hash password
    hashed = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()

    # E3: duplicate email check
    try:
        with sqlite3.connect(DB) as conn:
            cur = conn.execute(
                "INSERT INTO users (email, password) VALUES (?, ?)",
                (req.email, hashed),
            )
            user_id = cur.lastrowid
            row = conn.execute(
                "SELECT id, email, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="邮箱已注册")

    # E5: response must NOT contain password field
    return {"id": row[0], "email": row[1], "created_at": row[2]}
