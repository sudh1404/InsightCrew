"""
AI model configuration.

MODEL picks the main model and FALLBACK_MODEL (optional) a backup, both read from .env, e.g.
    MODEL="groq:qwen/qwen3.8-27b"
    MODEL="openrouter:nvidia/nemotron-3-ultra:free"     # any OpenRouter model, needs OPENROUTER_API_KEY
    FALLBACK_MODEL="google_genai:gemini-3.5-flash"
    SPECIALIST_MODEL="groq:openai/gpt-oss-20b"   # optional: a different model for the four specialists

Free tiers limit each model separately, so giving the supervisor and the specialists different models (or
different providers) roughly doubles how many questions you can ask before hitting a limit.
"""
import os

from dotenv import load_dotenv

load_dotenv()
from langchain.chat_models import init_chat_model  # noqa: E402

OPENROUTER_URL = "https://openrouter.ai/api/v1"

MODEL_NAME = os.getenv("MODEL", "groq:qwen/qwen3.8-27b")
FALLBACK_MODEL_NAME = os.getenv("FALLBACK_MODEL", "").strip()
SPECIALIST_MODEL_NAME = os.getenv("SPECIALIST_MODEL", "").strip()


def load_model(name: str):
    """Create a chat model from a "provider:model" name. "openrouter:..." goes through OpenRouter's
    OpenAI-compatible API, so one key gives access to hundreds of models (including free ones)."""
    if name.startswith("openrouter:"):
        return init_chat_model(name.removeprefix("openrouter:"), model_provider="openai", temperature=0,
                               base_url=OPENROUTER_URL, api_key=os.getenv("OPENROUTER_API_KEY"))
    return init_chat_model(name, temperature=0)


model = load_model(MODEL_NAME)
fallback_model = load_model(FALLBACK_MODEL_NAME) if FALLBACK_MODEL_NAME else None
specialist_model = load_model(SPECIALIST_MODEL_NAME) if SPECIALIST_MODEL_NAME else model


def resilience_middleware():
    """Retry a failed model call (waiting 2s, 4s, 8s - enough for free-tier rate limits), then hand it to the
    backup model (if one is set)."""
    from langchain.agents.middleware import ModelFallbackMiddleware, ModelRetryMiddleware

    middleware = []
    if fallback_model is not None:
        middleware.append(ModelFallbackMiddleware(fallback_model))
    middleware.append(ModelRetryMiddleware(max_retries=3, on_failure="error", initial_delay=2.0, max_delay=20.0))
    return middleware
