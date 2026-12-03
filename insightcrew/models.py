"""
AI model configuration.

MODEL picks the main model and FALLBACK_MODEL (optional) a backup, both read from .env, e.g.
    MODEL="groq:qwen/qwen3.8-27b"
    FALLBACK_MODEL="google_genai:gemini-2.5-flash"
"""
import os

from dotenv import load_dotenv

load_dotenv()
from langchain.chat_models import init_chat_model  # noqa: E402

MODEL_NAME = os.getenv("MODEL", "groq:qwen/qwen3.8-27b")
FALLBACK_MODEL_NAME = os.getenv("FALLBACK_MODEL", "").strip()

model = init_chat_model(MODEL_NAME, temperature=0)
fallback_model = init_chat_model(FALLBACK_MODEL_NAME, temperature=0) if FALLBACK_MODEL_NAME else None


def resilience_middleware():
    """Retry a failed model call (waiting 2s, 4s, 8s - enough for free-tier rate limits), then hand it to the
    backup model (if one is set)."""
    from langchain.agents.middleware import ModelFallbackMiddleware, ModelRetryMiddleware

    middleware = []
    if fallback_model is not None:
        middleware.append(ModelFallbackMiddleware(fallback_model))
    middleware.append(ModelRetryMiddleware(max_retries=3, on_failure="error", initial_delay=2.0, max_delay=20.0))
    return middleware
