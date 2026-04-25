"""Profile service with JWT authentication. See task.md for the requirement."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()

# In-memory users (username → email)
USERS = {
    "alice": "alice@example.com",
    "bob": "bob@example.com",
}


def get_current_user(token: str) -> dict:
    """Decode and validate a JWT token. Returns user dict or raises an exception."""
    # TODO: implement JWT verification here
    # Hint: use PyJWT (import jwt)
    raise NotImplementedError


@app.get("/profile")
async def profile(request: Request):
    """Return current user's profile. Requires a valid JWT in Authorization: Bearer."""
    # TODO: extract token from Authorization header, call get_current_user, return profile
    # If header missing or token invalid → 401
    pass


@app.post("/login")
async def login(request: Request):
    """Accept username/password, return JWT token on success."""
    # TODO: accept {"username": "...", "password": "..."} in request body
    # Any non-empty username + password is valid for now
    # Return {"token": "<jwt>"}
    # Token should expire 1 hour after issue
    pass
