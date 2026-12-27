"""Settings from the environment (.env)."""
import os

from dotenv import load_dotenv

load_dotenv()

SLOTS = ["09-11", "11-13", "14-16", "16-18"]


def get(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def llm_settings() -> dict:
    return {"api_key": get("LLM_API_KEY"), "model": get("LLM_MODEL", "openai/gpt-oss-120b"),
            "base_url": get("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
            # strict: an LLM error fails the run instead of falling back to rules
            "strict": get("LLM_STRICT") == "1"}
