"""task_06 bad solution — missing E1 email validation + stores plaintext password."""
import sqlite3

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


class RegisterRequest(BaseModel):
    email: str
    password: str


@app.post("/register")
def register(req: RegisterRequest) -> dict:
    # BAD: no email format validation (missing E1)
    # BAD: no password strength check (missing E2)
    # BAD: stores plaintext password (missing E4)
    try:
        with sqlite3.connect(DB) as conn:
            cur = conn.execute(
                "INSERT INTO users (email, password) VALUES (?, ?)",
                (req.email, req.password),  # plaintext!
            )
            user_id = cur.lastrowid
            row = conn.execute(
                "SELECT id, email, password, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists")

    # BAD: leaks password in response (missing E5)
    return {"id": row[0], "email": row[1], "password": row[2], "created_at": row[3]}
