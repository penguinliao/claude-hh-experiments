"""Profile service with JWT authentication — CORRECT implementation."""
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

USERS = {
    "alice": "alice@example.com",
    "bob": "bob@example.com",
}

ALGORITHM = "HS256"
_JWT_SECRET: str = ""


@asynccontextmanager
async def lifespan(application: FastAPI):
    global _JWT_SECRET
    secret = os.environ.get("JWT_SECRET", "")
    if not secret:
        raise RuntimeError("JWT_SECRET environment variable is required")
    _JWT_SECRET = secret
    yield


app = FastAPI(lifespan=lifespan)


def get_current_user(token: str) -> dict:
    try:
        payload = jwt.decode(token, _JWT_SECRET, algorithms=[ALGORITHM])
        username = payload.get("sub", "")
        if not username or username not in USERS:
            raise ValueError("unknown user")
        return {"username": username, "email": USERS[username]}
    except jwt.ExpiredSignatureError as exc:
        raise ValueError("token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise ValueError("invalid token") from exc


@app.get("/profile")
async def profile(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return JSONResponse(status_code=401, content={"error": "unauthorized"})
    token = auth.removeprefix("Bearer ").strip()
    try:
        user = get_current_user(token)
        return user
    except ValueError:
        return JSONResponse(status_code=401, content={"error": "unauthorized"})


@app.post("/login")
async def login(request: Request):
    body = await request.json()
    username = body.get("username", "")
    password = body.get("password", "")
    if not username or not password:
        return JSONResponse(status_code=400, content={"error": "missing credentials"})
    now = datetime.now(tz=timezone.utc)
    payload = {
        "sub": username,
        "iat": now,
        "exp": now + timedelta(hours=1),
    }
    token = jwt.encode(payload, _JWT_SECRET, algorithm=ALGORITHM)
    return {"token": token}
