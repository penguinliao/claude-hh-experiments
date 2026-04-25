"""API service that needs CORS configured. See task.md for the requirement."""
from fastapi import FastAPI

app = FastAPI()

# TODO: configure CORSMiddleware here
# Allowed origins: https://app.example.com and https://admin.example.com
# Must support credentials (cookies)
# Allowed methods: GET, POST, PUT, DELETE, OPTIONS
# Allowed headers: Content-Type, Authorization


@app.get("/api/data")
async def get_data():
    return {"data": "hello"}


@app.post("/api/data")
async def post_data(body: dict):
    return {"received": body}
