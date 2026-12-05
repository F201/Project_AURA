import asyncio
import logging
import os
import time
from dotenv import load_dotenv

from core.services.db import db
from core.services.db_common import DEFAULT_MODEL

load_dotenv()
logger = logging.getLogger(__name__)

_DEFAULTS = {
    "system_prompt": None,
    "model":         os.getenv("DEFAULT_LLM_MODEL", DEFAULT_MODEL),
    "provider":      "openrouter",
    "temperature":   0.7,
    "language":      os.getenv("AURA_DEFAULT_LANGUAGE", "id"),
}

_KEY_DEFAULTS = {
    "openrouter_api_key":       None,
    "firecrawl_api_key":        None,
    "firecrawl_base_url":       None,
    "semantic_scholar_api_key": None,
    "deepgram_api_key":         None,
    "cartesia_api_key":         None,
    "groq_api_key":             None,
    "ollama_base_url":          "http://localhost:11434",
    "livekit_url":              None,
    "livekit_api_key":          None,
    "livekit_api_secret":       None,
}


class SettingsService:
    def __init__(self):
        self._supabase = None
        if (os.getenv("DB_BACKEND") or "sqlite").strip().lower() == "supabase":
            supabase_url = os.getenv("SUPABASE_URL")
            supabase_key = os.getenv("SUPABASE_SERVICE_KEY")
            if supabase_url and supabase_key:
                try:
                    from supabase import create_client
                    self._supabase = create_client(supabase_url, supabase_key)
                except Exception as e:
                    logger.warning(f"Supabase opt-in unavailable for settings ({e}); using local DB.")

        self._cache: dict = {}
        self._cache_expiry = {"settings": 0.0, "keys": 0.0}
        self._TTL = 30.0
        self._KEY_TTL = 5.0

    async def get_settings(self) -> dict:
        now = time.time()
        if "settings" in self._cache and now < self._cache_expiry["settings"]:
            return self._cache["settings"]

        data = None
        if self._supabase:
            try:
                res = await asyncio.to_thread(
                    lambda: self._supabase.table("personality_settings").select("*").eq("id", 1).single().execute()
                )
                data = res.data
            except Exception as e:
                logger.warning(f"Supabase get_settings failed ({e}); falling back to local DB.")

        if not data:
            try:
                data = await asyncio.to_thread(db.get_settings)
            except Exception as e:
                logger.warning(f"Local DB get_settings failed: {e}")

        settings = {**_DEFAULTS, **{k: v for k, v in (data or {}).items() if v is not None}}
        self._cache["settings"] = settings
        self._cache_expiry["settings"] = now + self._TTL
        return settings

    async def update_settings(self, patch: dict) -> dict:
        self._cache.pop("settings", None)
        if self._supabase:
            try:
                res = await asyncio.to_thread(
                    lambda: self._supabase.table("personality_settings").update(patch).eq("id", 1).execute()
                )
                if res.data:
                    return {**_DEFAULTS, **res.data[0]}
            except Exception as e:
                logger.error(f"Supabase update_settings failed ({e}); updating local DB.")

        try:
            updated = await asyncio.to_thread(db.update_settings, patch)
            return {**_DEFAULTS, **{k: v for k, v in updated.items() if v is not None}}
        except Exception as e:
            logger.error(f"Local DB update_settings failed: {e}")
            return dict(_DEFAULTS)

    async def get_api_keys(self) -> dict:
        now = time.time()
        if "keys" in self._cache and now < self._cache_expiry["keys"]:
            return self._cache["keys"]

        data = None
        if self._supabase:
            try:
                res = await asyncio.to_thread(
                    lambda: self._supabase.table("api_keys").select("*").eq("id", 1).single().execute()
                )
                data = res.data
            except Exception as e:
                logger.warning(f"Supabase get_api_keys failed ({e}); falling back to local DB.")

        if not data:
            try:
                data = await asyncio.to_thread(db.get_api_keys)
            except Exception as e:
                logger.warning(f"Local DB get_api_keys failed: {e}")

        merged = {**_KEY_DEFAULTS, **(data or {})}
        # Overlay environment variables when DB value is unset
        env_map = {
            "openrouter_api_key": "OPENROUTER_API_KEY",
            "firecrawl_api_key": "FIRECRAWL_API_KEY",
            "firecrawl_base_url": "FIRECRAWL_BASE_URL",
            "semantic_scholar_api_key": "SEMANTIC_SCHOLAR_API_KEY",
            "deepgram_api_key": "DEEPGRAM_API_KEY",
            "cartesia_api_key": "CARTESIA_API_KEY",
            "groq_api_key": "GROQ_API_KEY",
            "ollama_base_url": "OLLAMA_BASE_URL",
            "livekit_url": "LIVEKIT_URL",
            "livekit_api_key": "LIVEKIT_API_KEY",
            "livekit_api_secret": "LIVEKIT_API_SECRET",
        }
        for field, env_name in env_map.items():
            if not merged.get(field) and os.getenv(env_name):
                merged[field] = os.getenv(env_name)

        self._cache["keys"] = merged
        self._cache_expiry["keys"] = now + self._KEY_TTL
        return merged

    async def update_api_keys(self, patch: dict) -> dict:
        self._cache.pop("keys", None)
        if self._supabase:
            try:
                res = await asyncio.to_thread(
                    lambda: self._supabase.table("api_keys").update(patch).eq("id", 1).execute()
                )
                if res.data:
                    return {**_KEY_DEFAULTS, **res.data[0]}
            except Exception as e:
                logger.error(f"Supabase update_api_keys failed ({e}); updating local DB.")

        try:
            updated = await asyncio.to_thread(db.update_api_keys, patch)
            return {**_KEY_DEFAULTS, **updated}
        except Exception as e:
            logger.error(f"Local DB update_api_keys failed: {e}")
            return dict(_KEY_DEFAULTS)


settings_service = SettingsService()
