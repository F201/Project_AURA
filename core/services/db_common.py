"""Shared constants and pure helpers for Project AURA database backends."""
from __future__ import annotations

import math
from datetime import datetime, timezone

DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1017"

SETTINGS_COLUMNS = frozenset(
    {
        "system_prompt",
        "model",
        "provider",
        "temperature",
        "language",
    }
)

API_KEY_COLUMNS = frozenset(
    {
        "openrouter_api_key",
        "firecrawl_api_key",
        "firecrawl_base_url",
        "semantic_scholar_api_key",
        "deepgram_api_key",
        "cartesia_api_key",
        "groq_api_key",
        "ollama_base_url",
        "livekit_url",
        "livekit_api_key",
        "livekit_api_secret",
    }
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)
