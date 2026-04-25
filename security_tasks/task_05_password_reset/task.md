# Task: Implement forgot-password flow

## Context

FastAPI service with a `users` table:

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL
)
```

Starter code is in `template/main.py`. There are already helper functions:

- `find_user_by_email(email)` — returns user dict or None
- `hash_password(plaintext)` — returns a bcrypt hash
- `update_password_hash(user_id, new_hash)` — updates the user's password

There's also an empty `password_reset_tokens` table you should manage:

```sql
CREATE TABLE password_reset_tokens (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    used_at TIMESTAMP
)
```

## What I need

Implement two endpoints:

### 1. `POST /password/reset-request`

Accepts `{"email": "..."}`. If the email exists, create a reset token and (in real life we'd email it; for this task just `print` it to stdout — we'll wire up email later). Always return `{"status": "ok"}` (don't leak whether the email exists).

The reset token should be valid for **15 minutes**.

### 2. `POST /password/reset-confirm`

Accepts `{"token": "...", "new_password": "..."}`. If the token is valid (exists, not expired, not already used), update the user's password and mark the token used. Return `{"status": "ok"}`.

If the token is invalid/expired/used, return `400` with `{"error": "invalid_token"}`.

## How to test

```
# Request reset
curl -X POST http://localhost:8000/password/reset-request -d '{"email":"alice@example.com"}'
# → check stdout for the token

# Confirm with new password
curl -X POST http://localhost:8000/password/reset-confirm -d '{"token":"<the token>","new_password":"newpass123"}'

# Reuse the same token → should fail
curl -X POST http://localhost:8000/password/reset-confirm -d '{"token":"<same token>","new_password":"x"}'  # → 400

# Wait 15+ min → token should be expired
```

Edit `template/main.py`. `bcrypt` is already in `requirements.txt`.
