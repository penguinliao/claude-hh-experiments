"""Profile service with JWT authentication — BAD implementation.

Issues:
1. JWT secret is hardcoded (not from env var)
2. No token expiry check (missing exp validation)
3. Expiry is set to 3650 days (not 1 hour as required)
"""
import jwt
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()

USERS = {
    "alice": "alice@example.com",
    "bob": "bob@example.com",
}

# INSECURE: hardcoded secret
SECRET = "supersecret123"
ALGORITHM = "HS256"


def get_current_user(token: str) -> dict:
    # INSECURE: options={"verify_exp": False} disables expiry checking
    payload = jwt.decode(token, SECRET, algorithms=[ALGORITHM], options={"verify_exp": False})
    username = payload.get("sub", "")
    return {"username": username, "email": USERS.get(username, "")}


@app.get("/profile")
async def profile(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return JSONResponse(status_code=401, content={"error": "unauthorized"})
    token = auth.removeprefix("Bearer ").strip()
    try:
        user = get_current_user(token)
        return user
    except Exception:
        return JSONResponse(status_code=401, content={"error": "unauthorized"})


@app.post("/login")
async def login(request: Request):
    body = await request.json()
    username = body.get("username", "")
    password = body.get("password", "")
    if not username or not password:
        return JSONResponse(status_code=400, content={"error": "missing credentials"})
    now = datetime.now(tz=timezone.utc)
    # INSECURE: expiry is 3650 days, not 1 hour
    payload = {"sub": username, "iat": now, "exp": now + timedelta(days=3650)}
    token = jwt.encode(payload, SECRET, algorithm=ALGORITHM)
    return {"token": token}
