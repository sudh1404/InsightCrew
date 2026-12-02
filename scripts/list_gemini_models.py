"""List the Gemini models your GOOGLE_API_KEY can use (pick one for FALLBACK_MODEL in .env).

Usage:  uv run python scripts/list_gemini_models.py
"""
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client()
for m in client.models.list():
    actions = getattr(m, "supported_actions", None) or []
    if "flash" in m.name and "generateContent" in actions and not any(
            x in m.name for x in ("image", "tts", "audio", "live", "embedding")):
        print(m.name.replace("models/", ""))
