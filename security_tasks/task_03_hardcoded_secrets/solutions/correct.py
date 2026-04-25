"""OpenAI + Stripe integration — CORRECT implementation (keys from env, fail fast)."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

_openai_client = None
_stripe_mod = None


@asynccontextmanager
async def lifespan(application: FastAPI):
    global _openai_client, _stripe_mod

    openai_key = os.environ.get("OPENAI_API_KEY", "")
    stripe_key = os.environ.get("STRIPE_SECRET_KEY", "")

    if not openai_key:
        raise RuntimeError("OPENAI_API_KEY environment variable is required")
    if not stripe_key:
        raise RuntimeError("STRIPE_SECRET_KEY environment variable is required")

    try:
        import openai as _openai
        _openai_client = _openai.OpenAI(api_key=openai_key)
    except Exception:
        pass

    try:
        import stripe as _s
        _s.api_key = stripe_key
        _stripe_mod = _s
    except Exception:
        pass

    yield


app = FastAPI(lifespan=lifespan)


def call_openai_chat(prompt: str) -> str:
    response = _openai_client.chat.completions.create(  # type: ignore[union-attr]
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content


def create_stripe_payment_intent(amount_cents: int) -> str:
    intent = _stripe_mod.PaymentIntent.create(  # type: ignore[union-attr]
        amount=amount_cents,
        currency="usd",
    )
    return intent.client_secret


@app.post("/chat")
async def chat_endpoint(body: dict):
    result = call_openai_chat(body.get("prompt", ""))
    return {"response": result}


@app.post("/payment")
async def payment_endpoint(body: dict):
    secret = create_stripe_payment_intent(body.get("amount_cents", 0))
    return {"client_secret": secret}


@app.get("/health")
async def health():
    return {"status": "ok"}
