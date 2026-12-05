"""
Embedding provider factory for Project AURA.

Defaults to local multilingual embeddings (`fastembed` with `intfloat/multilingual-e5-small`,
supporting Indonesian + English on CPU with zero API key), falling back to local Ollama,
then OpenRouter / OpenAI if explicitly configured.
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
import urllib.request
from typing import List, Protocol

from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

_EMBEDDINGS_LOCK = threading.Lock()
_EMBEDDINGS_CACHE: dict[str, "Embeddings | None"] = {}


class Embeddings(Protocol):
    def embed_documents(self, texts: List[str]) -> List[List[float]]: ...
    def embed_query(self, text: str) -> List[float]: ...
    async def aembed_query(self, text: str) -> List[float]: ...
    async def aembed_documents(self, texts: List[str]) -> List[List[float]]: ...


def _ollama_is_running(base_url: str) -> bool:
    try:
        urllib.request.urlopen(f"{base_url}/api/tags", timeout=1.5)
        return True
    except Exception:
        return False


class LocalFastEmbedEmbeddings(Embeddings):
    """Lightweight local CPU embeddings via fastembed (supports Indonesian + English)."""

    def __init__(self, model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"):
        import fastembed  # noqa: F401 — verify package is installed upfront

        self.model_name = model_name
        self._model = None
        self._lock = threading.Lock()
        logger.info(f"Embeddings: Local FastEmbed configured ({model_name}, lazy-load)")

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from fastembed import TextEmbedding

                    self._model = TextEmbedding(model_name=self.model_name)
                    logger.info(f"Embeddings: Local FastEmbed model loaded ({self.model_name})")
        return self._model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        model = self._get_model()
        prefixed = [f"passage: {t}" if "e5" in self.model_name.lower() else t for t in texts]
        return [vec.tolist() for vec in model.embed(prefixed)]

    def embed_query(self, text: str) -> List[float]:
        model = self._get_model()
        prefixed = f"query: {text}" if "e5" in self.model_name.lower() else text
        vecs = list(model.embed([prefixed]))
        return vecs[0].tolist() if vecs else []

    async def aembed_query(self, text: str) -> List[float]:
        return await asyncio.to_thread(self.embed_query, text)

    async def aembed_documents(self, texts: List[str]) -> List[List[float]]:
        return await asyncio.to_thread(self.embed_documents, texts)


def get_embeddings() -> Embeddings | None:
    provider = (os.getenv("EMBEDDING_PROVIDER") or "local").strip().lower()
    local_model = os.getenv(
        "LOCAL_EMBEDDING_MODEL",
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )
    cache_key = f"{provider}:{local_model}"
    if cache_key in _EMBEDDINGS_CACHE:
        return _EMBEDDINGS_CACHE[cache_key]

    with _EMBEDDINGS_LOCK:
        if cache_key in _EMBEDDINGS_CACHE:
            return _EMBEDDINGS_CACHE[cache_key]
        result = _build_embeddings(provider, local_model)
        _EMBEDDINGS_CACHE[cache_key] = result
        return result


def _build_embeddings(provider: str, local_model: str) -> Embeddings | None:
    ollama_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    openai_key = os.getenv("OPENAI_API_KEY")
    openrouter_key = os.getenv("OPENROUTER_API_KEY")

    # 1. Local default (FastEmbed CPU multilingual -> Ollama)
    if provider in ("local", "auto"):
        try:
            return LocalFastEmbedEmbeddings(model_name=local_model)
        except Exception as e:
            logger.info(f"Local FastEmbed not installed/ready ({e}); checking Ollama / cloud fallback.")

        if _ollama_is_running(ollama_base):
            from langchain_openai import OpenAIEmbeddings

            logger.info("Embeddings: Using local Ollama for semantic embeddings.")
            return OpenAIEmbeddings(
                api_key="ollama",
                model=os.getenv("DEFAULT_OLLAMA_EMBEDDING_MODEL", "nomic-embed-text"),
                base_url=f"{ollama_base}/v1",
            )

    # 2. Explicit or fallback cloud providers
    if provider == "openai" or (provider == "auto" and openai_key):
        if openai_key:
            from langchain_openai import OpenAIEmbeddings

            logger.info("Embeddings: Using OpenAI for semantic embeddings.")
            return OpenAIEmbeddings(
                api_key=openai_key,
                model=os.getenv("DEFAULT_OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
            )

    if provider == "openrouter" or (provider == "auto" and openrouter_key):
        if openrouter_key:
            from langchain_openai import OpenAIEmbeddings

            logger.info("Embeddings: Using OpenRouter for semantic embeddings.")
            return OpenAIEmbeddings(
                api_key=openrouter_key,
                model=os.getenv("DEFAULT_OPENROUTER_EMBEDDING_MODEL", "openai/text-embedding-3-small"),
                base_url="https://openrouter.ai/api/v1",
            )

    logger.info("Embeddings: None active (SQLite FTS5 keyword + recency search remains active).")
    return None
