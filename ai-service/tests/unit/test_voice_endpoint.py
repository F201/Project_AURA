"""Contract tests for /api/v1/chat/voice and /api/v1/memory/extract endpoints."""
import json
import pytest
from unittest.mock import AsyncMock, patch


async def _collect_sse(response) -> list[dict]:
    chunks = []
    async for line in response.aiter_lines():
        if line.startswith("data: "):
            payload = line[6:].strip()
            if payload == "[DONE]":
                chunks.append({"_done": True})
            else:
                try:
                    chunks.append(json.loads(payload))
                except json.JSONDecodeError:
                    pass
    return chunks


def _auth_headers(settings):
    return {"Authorization": f"Bearer {settings.INTERNAL_API_KEY}"}


@pytest.mark.asyncio
async def test_voice_rejects_missing_auth(async_client):
    r = await async_client.post("/api/v1/chat/voice", json={"message": "halo"})
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_voice_rejects_wrong_token(async_client):
    r = await async_client.post(
        "/api/v1/chat/voice",
        json={"message": "halo"},
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_voice_streams_expression_tool_and_tokens(async_client):
    from app.core.config import settings

    async def fake_astream(initial_state):
        assert initial_state["mode"] == "voice"
        yield {"type": "expression", "expressions": ["ghost", "smile"], "duration": 5.5}
        yield {"type": "emotion", "emotion": "ghost"}
        yield {"type": "token", "text": "Halo! "}
        yield {"type": "token", "text": "Aku AURA."}
        yield {"type": "done", "conversation_id": initial_state["conversation_id"]}

    with patch("app.api.v1.chat.brain.astream", new=fake_astream):
        async with async_client.stream(
            "POST",
            "/api/v1/chat/voice",
            json={
                "message": "halo",
                "identity": "voice-user-1",
                "conversation_id": "aaaaaaaa-0000-0000-0000-000000000001",
            },
            headers=_auth_headers(settings),
        ) as resp:
            assert resp.status_code == 200
            events = await _collect_sse(resp)

    expr_ev = next((e for e in events if e.get("type") == "expression"), None)
    assert expr_ev is not None
    assert expr_ev["expressions"] == ["ghost", "smile"]
    assert expr_ev["duration"] == 5.5
    combined = "".join(e.get("text", "") for e in events if e.get("type") == "token")
    assert combined == "Halo! Aku AURA."
    assert events[-1] == {"_done": True}


@pytest.mark.asyncio
async def test_memory_extract_endpoint_requires_auth_and_runs_engine(async_client):
    from app.core.config import settings

    # Unauthenticated request must be rejected
    r_unauth = await async_client.post(
        "/api/v1/memory/extract",
        json={"conversation_id": "conv-1", "identity": "voice-user-1"},
    )
    assert r_unauth.status_code == 403

    mock_facts = [{"id": "m1", "category": "research", "content": "User tertarik riset RAG"}]
    with patch(
        "app.api.v1.memory.memory_engine.extract_and_save_facts",
        new=AsyncMock(return_value=mock_facts),
    ) as mock_extract:
        r = await async_client.post(
            "/api/v1/memory/extract",
            json={"conversation_id": "conv-1", "identity": "voice-user-1"},
            headers=_auth_headers(settings),
        )
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "success"
        assert data["facts_saved"] == 1
        mock_extract.assert_awaited_once_with("conv-1", identity="voice-user-1")


def test_backend_url_strips_full_api_path():
    def derive(url: str) -> str:
        return url.split("/api/v1")[0]

    assert derive("http://127.0.0.1:8001/api/v1/chat/voice") == "http://127.0.0.1:8001"
    assert derive("http://127.0.0.1:8001/api/v1") == "http://127.0.0.1:8001"
    assert derive("http://ai-service:8001/api/v1/chat/voice") == "http://ai-service:8001"
