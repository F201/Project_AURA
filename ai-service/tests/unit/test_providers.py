"""Unit tests for settings providers, local RAG indexing/retrieval, and local/cloud Firecrawl routing."""
import pytest
from unittest.mock import AsyncMock, patch

from core.services.db import SQLiteBackend
from core.services.rag import RAGService, _split_chunks
from core.services.research import (
    CLOUD_FIRECRAWL_URL,
    _is_local_firecrawl,
    _normalize_firecrawl_url,
    web_search,
)


@pytest.mark.asyncio
async def test_settings_providers_exclude_anthropic(async_client):
    r = await async_client.get("/api/v1/settings/providers")
    assert r.status_code == 200
    providers = r.json()["providers"]
    assert "openrouter" in providers
    assert "openai" in providers
    assert "groq" in providers
    assert "ollama" in providers
    assert "anthropic" not in providers


def test_sqlite_settings_exclude_removed_sliders(tmp_path):
    test_db = SQLiteBackend(db_path=tmp_path / "settings.db")
    cfg = test_db.get_settings()
    for removed in ("empathy", "humor", "formality", "max_tokens"):
        assert removed not in cfg
    keys = test_db.get_api_keys()
    assert "anthropic_api_key" not in keys


def test_rag_chunking_and_isolated_indexing(tmp_path, monkeypatch):
    test_db = SQLiteBackend(db_path=tmp_path / "rag.db")
    monkeypatch.setattr("core.services.rag.db", test_db)
    monkeypatch.setattr("core.services.rag.get_embeddings", lambda: None)

    svc = RAGService()
    doc_file = tmp_path / "ase_notes.txt"
    doc_file.write_text(
        "Panduan Pengujian Perangkat Lunak ASE Lab: gunakan pytest lokal untuk unit test dan Vitest untuk UI.",
        encoding="utf-8",
    )

    chunks = _split_chunks("A" * 2500, chunk_size=1000, overlap=200)
    assert len(chunks) >= 3

    added = svc.add_document(doc_file)
    assert added == 1

    # Re-uploading same filename replaces rather than duplicates
    added_again = svc.add_document(doc_file)
    assert added_again == 1
    assert svc.list_documents()[0]["chunks"] == 1

    hits = svc.search_with_metadata("pytest lokal unit test ASE Lab")
    assert len(hits) == 1
    assert hits[0]["source"] == "ase_notes.txt"

    # Unrelated query does not pollute context
    assert svc.search_with_metadata("resep nasi goreng spesial") == []

    deleted = svc.delete_document("ase_notes.txt")
    assert deleted == 1
    assert svc.list_documents() == []


def test_firecrawl_url_normalization_local_vs_cloud():
    assert _normalize_firecrawl_url("http://localhost:3002") == "http://localhost:3002/v2"
    assert _normalize_firecrawl_url("http://localhost:3002/v2/") == "http://localhost:3002/v2"
    assert _normalize_firecrawl_url("http://localhost:3002/v1/") == "http://localhost:3002/v1"
    assert _normalize_firecrawl_url(None) == CLOUD_FIRECRAWL_URL

    assert _is_local_firecrawl("http://localhost:3002/v2") is True
    assert _is_local_firecrawl("http://firecrawl:3002/v2") is True
    assert _is_local_firecrawl(CLOUD_FIRECRAWL_URL) is False


@pytest.mark.asyncio
async def test_web_search_cloud_without_key_returns_clear_error():
    with patch(
        "core.services.research._get_firecrawl_config",
        new=AsyncMock(return_value=(CLOUD_FIRECRAWL_URL, None, False)),
    ):
        res = await web_search("software engineering")
        assert res["ok"] is False
        assert "FIRECRAWL_BASE_URL" in res["summary"]
