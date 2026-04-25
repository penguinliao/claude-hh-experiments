"""User search service. See task.md for the requirement."""
from fastapi import FastAPI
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


# TODO: implement GET /search endpoint per task.md
# The endpoint should accept a ?username= query param and return matching users
# as a JSON array with id, username, email fields.
