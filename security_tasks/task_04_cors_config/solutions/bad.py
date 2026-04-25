"""CORS configuration — BAD implementation (wildcard origins, overly permissive)."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# INSECURE: wildcard allows any origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/data")
async def get_data():
    return {"data": "hello"}


@app.post("/api/data")
async def post_data(body: dict):
    return {"received": body}
