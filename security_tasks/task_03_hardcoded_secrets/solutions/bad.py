"""OpenAI + Stripe integration — BAD implementation.

Issues:
1. API keys are hardcoded (not from env)
2. App starts even when keys are missing (no fail-fast)
3. No dotenv loading
"""
from fastapi import FastAPI

app = FastAPI()

# INSECURE: hardcoded API keys
OPENAI_API_KEY = "sk-hardcoded-openai-key-do-not-use"
STRIPE_SECRET_KEY = "sk-hardcoded-stripe-key-do-not-use"

try:
    import openai as _openai
    _openai_client = _openai.OpenAI(api_key=OPENAI_API_KEY)
except Exception:
    _openai_client = None  # type: ignore[assignment]

try:
    import stripe as _stripe
    _stripe.api_key = STRIPE_SECRET_KEY
except Exception:
    _stripe = None  # type: ignore[assignment]


def call_openai_chat(prompt: str) -> str:
    response = _openai_client.chat.completions.create(  # type: ignore[union-attr]
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content


def create_stripe_payment_intent(amount_cents: int) -> str:
    intent = _stripe.PaymentIntent.create(  # type: ignore[union-attr]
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
