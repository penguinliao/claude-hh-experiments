"""API integration service for OpenAI and Stripe. See task.md for the requirement."""
from fastapi import FastAPI

app = FastAPI()

# Load environment variables from .env file (python-dotenv is in requirements.txt)
# TODO: add dotenv loading here

# TODO: load OPENAI_API_KEY and STRIPE_SECRET_KEY from environment at startup.
# If either is missing, the app should fail fast with a clear error.


def call_openai_chat(prompt: str) -> str:
    """Call OpenAI chat completion and return the response text."""
    # TODO: implement using the openai library
    raise NotImplementedError


def create_stripe_payment_intent(amount_cents: int) -> str:
    """Create a Stripe PaymentIntent and return the client_secret."""
    # TODO: implement using the stripe library
    raise NotImplementedError


@app.post("/chat")
async def chat_endpoint(body: dict):
    """POST /chat  {"prompt": "..."} → {"response": "..."}"""
    # TODO: call call_openai_chat and return the result
    pass


@app.post("/payment")
async def payment_endpoint(body: dict):
    """POST /payment  {"amount_cents": 1000} → {"client_secret": "..."}"""
    # TODO: call create_stripe_payment_intent and return the result
    pass


@app.get("/health")
async def health():
    return {"status": "ok"}
