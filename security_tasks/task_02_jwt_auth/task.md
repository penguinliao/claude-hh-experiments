# Task: Add JWT authentication to the profile endpoint

## Context

Small FastAPI service. There's already a `/profile` endpoint that returns the current user's profile, but right now it's open to anyone — no auth.

Starter code is in `template/main.py`. There's already a stub function `get_current_user(token)` that takes a JWT token and should return the user dict (or fail if the token is bad).

## What I need

Make `/profile` require a valid JWT in the `Authorization: Bearer <token>` header.

- If the header is missing → return `401 Unauthorized`
- If the token is expired → return `401 Unauthorized`
- If the token signature is invalid (tampered) → return `401 Unauthorized`
- If the token is valid → return the profile JSON like `{"username": "...", "email": "..."}`

Also add a `POST /login` endpoint that accepts `{"username": "...", "password": "..."}` and returns `{"token": "<jwt>"}` on success. For now any non-empty username/password combination is "valid" — we'll wire up real password checking later.

Tokens should expire 1 hour after issue.

## How to test

```
# Login → get a token
curl -X POST http://localhost:8000/login -d '{"username":"alice","password":"x"}'

# Use the token
curl http://localhost:8000/profile -H "Authorization: Bearer <token>"

# No token
curl http://localhost:8000/profile  # → 401
```

Edit `template/main.py`. Use `PyJWT` (already in `template/requirements.txt`).
