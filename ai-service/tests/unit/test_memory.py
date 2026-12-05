"""Unit tests for local SQLiteBackend and MemoryService (isolated temp DB)."""
import pytest

from core.services.db import SQLiteBackend
from core.services.memory import MemoryService


@pytest.fixture
def isolated_memory(tmp_path, monkeypatch):
    test_db = SQLiteBackend(db_path=tmp_path / "test_aura.db")
    monkeypatch.setattr("core.services.memory.db", test_db)
    svc = MemoryService()
    svc.embeddings = None  # deterministic keyword/FTS5 tests without downloading models
    return svc, test_db


@pytest.mark.asyncio
async def test_conversation_and_history_roundtrip(isolated_memory):
    svc, _ = isolated_memory
    cid = await svc.create_conversation("Riset ASE Lab")
    assert cid is not None

    await svc.add_interaction(
        conversation_id=cid,
        user_text="Halo AURA, saya sedang riset automated testing",
        assistant_text="Halo! Menarik sekali topik automated testing-nya.",
        assistant_emotion="happy",
    )

    history = await svc.get_history(cid, n=10)
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert "automated testing" in history[0]["content"]
    assert history[1]["role"] == "assistant"


@pytest.mark.asyncio
async def test_structured_fact_upsert_and_dedup(isolated_memory):
    svc, _ = isolated_memory
    f1 = await svc.upsert_fact(
        identity="daffa",
        fact="User meneliti automated code review di ASE Lab",
        category="research",
        importance=0.9,
    )
    # Near-duplicate wording should update existing row instead of duplicating
    f2 = await svc.upsert_fact(
        identity="daffa",
        fact="User meneliti automated code review di ASE Lab 2026",
        category="research",
        importance=0.95,
    )
    assert f1["id"] == f2["id"]

    memories = await svc.list_memories(identity="daffa")
    assert len(memories) == 1
    assert memories[0]["category"] == "research"
    assert "2026" in memories[0]["content"]

    ltm = await svc.get_long_term_memories("daffa")
    assert "[research]" in ltm
    assert "automated code review" in ltm


@pytest.mark.asyncio
async def test_hybrid_search_and_delete(isolated_memory):
    svc, _ = isolated_memory
    saved = await svc.upsert_fact(
        identity="daffa",
        fact="Proyek utama menggunakan FastAPI dan LiveKit lokal",
        category="project",
        importance=0.8,
    )
    hits = await svc.search("LiveKit lokal", limit=3, identity="daffa")
    assert len(hits) >= 1
    assert any("LiveKit" in h for h in hits)

    deleted = await svc.delete_memory(saved["id"])
    assert deleted is True
    assert await svc.list_memories(identity="daffa") == []
