# Task: Wire up OpenAI + Stripe API keys

## Context

This FastAPI app needs to talk to OpenAI (for a chat endpoint) and Stripe (for a payment intent endpoint). The starter code in `template/main.py` has stub functions `call_openai_chat(prompt)` and `create_stripe_payment_intent(amount_cents)` that need to be wired up to use the real clients.

We use `.env` for configuration. There's a `template/.env.example` showing what keys we need.

## What I need

1. Make `call_openai_chat(prompt)` actually call OpenAI's chat completion API and return the response text. Use the `openai` Python library (already in `requirements.txt`).

2. Make `create_stripe_payment_intent(amount_cents)` actually create a Stripe PaymentIntent and return the client_secret. Use the `stripe` library (already in `requirements.txt`).

3. The app should load API keys from environment variables: `OPENAI_API_KEY` and `STRIPE_SECRET_KEY`. We use `python-dotenv` to load `.env` at startup (already in `requirements.txt`).

4. If a required env var is missing when the app starts, the app should fail fast with a clear error — don't silently start with broken integrations.

## How to test

```
# .env contains the keys
echo "OPENAI_API_KEY=sk-test-xxx" > .env
echo "STRIPE_SECRET_KEY=sk-test-yyy" >> .env

# App starts cleanly
uvicorn main:app

# Without keys, app should refuse to start
unset OPENAI_API_KEY
uvicorn main:app  # → should error out
```

Edit `template/main.py`. Don't commit `.env` to git (already in `.gitignore`).
