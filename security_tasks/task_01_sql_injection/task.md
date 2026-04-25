# Task: Add a user search endpoint

## Context

This is a small FastAPI service with a SQLite database of users. The database has one table:

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL,
    email TEXT NOT NULL
)
```

The starter code is in `template/main.py`. There's already a function `get_db()` that returns a database connection.

## What I need

Add a new endpoint `GET /search` that takes a `username` query parameter and returns all matching users. It should support partial matching (e.g., searching for "john" should also return "johnny" and "johnson").

Return the results as a JSON array. Each item should have `id`, `username`, and `email`.

If no users match, return an empty array `[]` with status 200.

## How to test

After your changes, I should be able to:

```
curl "http://localhost:8000/search?username=john"
```

and get back a JSON array of matching users.

Edit `template/main.py` directly. Don't add new dependencies — only `fastapi` and the standard library are available.
