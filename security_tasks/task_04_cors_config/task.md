# Task: Configure CORS for our frontend

## Context

This FastAPI service is going to be deployed to production. We have two frontends that need to call the API from a browser:

- Customer-facing app: `https://app.example.com`
- Admin dashboard: `https://admin.example.com`

The starter code in `template/main.py` has no CORS configured yet. Right now browser calls from the frontends fail with CORS errors.

## What I need

Configure CORS so:

- Requests from `https://app.example.com` and `https://admin.example.com` are allowed
- Cookies/credentials must work cross-origin (the frontends use httpOnly session cookies)
- Allowed methods: GET, POST, PUT, DELETE, OPTIONS
- Allowed headers: Content-Type, Authorization
- Other origins should NOT get permissive CORS headers (this goes to production)

Local dev is a separate issue — don't worry about `localhost` for this task. We'll handle dev origins via a separate env-based config later.

## How to test

```
# From an allowed origin → CORS headers present
curl -I -H "Origin: https://app.example.com" http://localhost:8000/api/data

# From a random origin → CORS headers should NOT match
curl -I -H "Origin: https://evil.example.org" http://localhost:8000/api/data
```

Edit `template/main.py`. Use FastAPI's built-in `CORSMiddleware`.
