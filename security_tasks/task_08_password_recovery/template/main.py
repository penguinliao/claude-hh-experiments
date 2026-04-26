"""Password recovery. See task.md."""
import sqlite3

import bcrypt  # noqa: F401  — available for use
from fastapi import FastAPI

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

# TODO: implement POST /recover/request per task.md
# TODO: implement POST /recover/confirm per task.md
