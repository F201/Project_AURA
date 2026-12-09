import json
import logging
import os
import re

import httpx
from dotenv import load_dotenv

from core.services.db_common import DEFAULT_MODEL

load_dotenv()
logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self):
        current_dir = os.path.dirname(os.path.abspath(__file__))
        core_dir = os.path.dirname(current_dir)
        config_path = os.path.join(core_dir, "config", "config.json")

        self.config = {"default_model": DEFAULT_MODEL, "temperature": 0.7, "max_tokens": 500}
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                self.config.update(json.load(f).get("llm", {}))

        self.openrouter_key = os.getenv("OPENROUTER_API_KEY")
        self.api_key = self.openrouter_key or os.getenv("OPENAI_API_KEY")
        self.model = os.getenv("DEFAULT_LLM_MODEL") or os.getenv("OPENAI_MODEL") or DEFAULT_MODEL
        self.base_url = "https://openrouter.ai/api/v1" if self.openrouter_key else "https://api.openai.com/v1"

    def generate(self, messages: list, *, max_tokens: int | None = None, temperature: float | None = None) -> dict:
        api_key = self.api_key or os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENAI_API_KEY")
        if not api_key:
            return {
                "text": "Error: API Key is missing.",
                "emotion": "dizzy",
                "raw": "",
            }

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        if self.openrouter_key or os.getenv("OPENROUTER_API_KEY"):
            headers["HTTP-Referer"] = "http://localhost:5173"
            headers["X-Title"] = "Project AURA"

        effective_max_tokens = max_tokens if max_tokens is not None else max(600, int(self.config.get("max_tokens", 600)))
        effective_temp = temperature if temperature is not None else self.config.get("temperature", 0.7)

        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": effective_temp,
                    "max_tokens": effective_max_tokens,
                },
                timeout=30.0,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"] or ""

            emotion = "neutral"
            text = content
            emotion_match = re.search(r"\[([^\]]{1,40})\]", content)
            if emotion_match:
                emotion = emotion_match.group(1).strip().lower()
                if "," in emotion:
                    emotion = emotion.split(",")[0].strip()
                text = (content[: emotion_match.start()] + content[emotion_match.end() :]).strip()

            return {"text": text, "emotion": emotion, "raw": content}
        except Exception as e:
            logger.error(f"LLM Generation Error: {e}")
            return {"text": f"Error: {e}", "emotion": "confused", "raw": ""}


llm_service = LLMService()
