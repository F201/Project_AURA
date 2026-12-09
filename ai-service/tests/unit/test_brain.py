"""Unit tests for core.brain.graph (AuraBrain, emotion parsing, DSML scrubbing, RAG injection)."""
import pytest
from unittest.mock import AsyncMock, patch

from core.brain.graph import (
    AuraBrain,
    _dedupe_sources,
    _parse_emotion_and_text,
    _scrub_leaked_markup,
)


def test_parse_emotion_and_text():
    emotion, text = _parse_emotion_and_text("[happy] Halo dari ASE Lab!")
    assert emotion == "happy"
    assert text == "Halo dari ASE Lab!"

    emotion2, text2 = _parse_emotion_and_text("[excited, smile] Keren banget!")
    assert emotion2 == "excited"
    assert text2 == "Keren banget!"

    emotion3, text3 = _parse_emotion_and_text("Tanpa tag emosi.")
    assert emotion3 == "neutral"
    assert text3 == "Tanpa tag emosi."


def test_scrub_leaked_dsml_and_xml_markup():
    dirty = "[curious] Hasil riset.<｜DSML｜function_calls><invoke name='web_search'></invoke>"
    cleaned = _scrub_leaked_markup(dirty)
    assert "DSML" not in cleaned
    assert cleaned == "[curious] Hasil riset."

    dirty_xml = "Jawaban akhir.<function_calls><invoke>foo</invoke>"
    assert _scrub_leaked_markup(dirty_xml) == "Jawaban akhir."


def test_dedupe_sources():
    sources = [
        {"title": "Paper A", "url": "https://arxiv.org/abs/1"},
        {"title": "Paper A dup", "url": "https://arxiv.org/abs/1"},
        {"title": "Doc 1", "url": ""},
        {"title": "Doc 1", "url": ""},
    ]
    deduped = _dedupe_sources(sources)
    assert len(deduped) == 2


@pytest.mark.asyncio
async def test_brain_prepare_context_injects_rag_and_memory():
    brain = AuraBrain()
    with (
        patch("core.brain.graph.memory_service.get_history", new=AsyncMock(return_value=[])),
        patch("core.brain.graph.memory_service.get_long_term_memories", new=AsyncMock(return_value="- User riset LLM")),
        patch("core.brain.graph.memory_service.search", new=AsyncMock(return_value=["Topik sebelumnya: RAG"])),
        patch("core.brain.graph.memory_service.get_conversation_summary", new=AsyncMock(return_value="Ringkasan")),
        patch(
            "core.brain.graph.rag_service.asearch_with_metadata",
            new=AsyncMock(
                return_value=[{"source": "handbook.pdf", "content": "Koordinator ASE Lab: Dr. Bima", "score": 0.82}]
            ),
        ),
        patch("core.services.prompter.settings_service.get_settings", new=AsyncMock(return_value={"language": "id"})),
    ):
        user_text, conv_id, identity, mode, msgs, rag_hits = await brain._prepare_context(
            {
                "messages": [{"role": "user", "content": "Siapa koordinator ASE Lab?"}],
                "conversation_id": "default",
                "identity": "daffa",
                "mode": "text",
            }
        )
        assert user_text == "Siapa koordinator ASE Lab?"
        assert len(rag_hits) == 1
        sys_prompt = msgs[0]["content"]
        assert "[UPLOADED KNOWLEDGE BASE DOCUMENTS (RAG)]" in sys_prompt
        assert "handbook.pdf" in sys_prompt
        assert "Dr. Bima" in sys_prompt
        assert "User riset LLM" in sys_prompt


@pytest.mark.asyncio
async def test_brain_astream_emits_rag_source_and_expression_tool():
    brain = AuraBrain()

    async def fake_stream_round(client, llm_cfg, oai_messages, tools=None, tool_choice="auto"):
        assert tools is not None
        assert tool_choice == "required"
        assert any(t["function"]["name"] == "set_avatar_expression" for t in tools)
        yield {
            "kind": "tool_calls",
            "tool_calls": [
                {
                    "id": "call_expr_1",
                    "type": "function",
                    "function": {
                        "name": "set_avatar_expression",
                        "arguments": '{"expressions": ["Ghost", "SmileLock"], "duration": 6.0}',
                    },
                }
            ],
        }
        for chunk in ["Koordinatornya ", "Dr. Bima!"]:
            yield {"kind": "delta", "text": chunk}

    with (
        patch.object(
            brain,
            "_prepare_context",
            new=AsyncMock(
                return_value=(
                    "Siapa koordinator?",
                    "default",
                    "daffa",
                    "voice",
                    [{"role": "system", "content": "sys"}, {"role": "user", "content": "Siapa koordinator?"}],
                    [{"source": "handbook.pdf", "content": "Dr. Bima", "score": 0.85}],
                )
            ),
        ),
        patch(
            "core.brain.graph._get_llm_config",
            new=AsyncMock(
                return_value={
                    "api_key": "test-key",
                    "base_url": "https://openrouter.ai/api/v1",
                    "headers": {},
                    "model": "deepseek/deepseek-v4.1-flash-1017",
                    "temperature": 0.7,
                }
            ),
        ),
        patch("core.brain.graph._stream_completion_round", new=fake_stream_round),
    ):
        events = [ev async for ev in brain.astream({"messages": [{"role": "user", "content": "Siapa?"}], "mode": "voice"})]

    types = [e["type"] for e in events]
    assert "tool" in types
    assert "expression" in types
    assert "sources" in types
    assert "emotion" in types
    assert "token" in types
    assert "done" in types
    expr_ev = next(e for e in events if e["type"] == "expression")
    assert expr_ev["expressions"] == ["ghost", "smile"]
    assert expr_ev["duration"] == 6.0
    text = "".join(e["text"] for e in events if e["type"] == "token")
    assert "Dr. Bima" in text


@pytest.mark.asyncio
async def test_brain_parallel_expression_and_multiple_research_tools():
    import core.brain.graph as graph_mod

    brain = AuraBrain()
    call_round = 0
    seen_tools_payload = []

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            nonlocal call_round
            if call_round == 1:
                yield 'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"c1","function":{"name":"set_avatar_expression","arguments":"{\\"expressions\\":[\\"curious idle\\"],\\"duration\\":5.0}"}},{"index":1,"id":"c2","function":{"name":"search_arxiv_papers","arguments":"{\\"query\\":\\"RAG\\"}"}},{"index":2,"id":"c3","function":{"name":"web_search","arguments":"{\\"query\\":\\"FastAPI\\"}"}}]}}]}'
            else:
                yield 'data: {"choices":[{"delta":{"content":"Ini hasil riset paralelnya!"}}]}'
            yield "data: [DONE]"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class FakeClient:
        def stream(self, method, url, headers=None, json=None):
            nonlocal call_round
            call_round += 1
            seen_tools_payload.append(json)
            return FakeResponse()

    async def fake_exec_research(name, args):
        return {
            "tool": name,
            "ok": True,
            "summary": f"Result for {name}: {args.get('query')}",
            "sources": [{"type": "web", "title": name, "url": f"https://example.com/{name}"}],
        }

    with (
        patch.object(
            brain,
            "_prepare_context",
            new=AsyncMock(
                return_value=(
                    "Cari paper RAG dan info FastAPI",
                    "default",
                    "daffa",
                    "voice",
                    [{"role": "system", "content": "sys"}, {"role": "user", "content": "Cari paper RAG dan info FastAPI"}],
                    [],
                )
            ),
        ),
        patch(
            "core.brain.graph._get_llm_config",
            new=AsyncMock(
                return_value={
                    "api_key": "test-key",
                    "base_url": "https://openrouter.ai/api/v1",
                    "headers": {},
                    "model": "deepseek/deepseek-v4.1-flash-1017",
                    "temperature": 0.7,
                }
            ),
        ),
        patch.object(graph_mod, "_get_http_client", return_value=FakeClient()),
        patch("core.brain.graph.execute_research_tool", side_effect=fake_exec_research) as mock_exec,
    ):
        events = [ev async for ev in brain.astream({"messages": [{"role": "user", "content": "Cari paper RAG"}], "mode": "voice"})]

    assert seen_tools_payload[0].get("parallel_tool_calls") is True
    assert mock_exec.call_count == 2
    expr_idx = next(i for i, e in enumerate(events) if e["type"] == "expression")
    src_idx = next(i for i, e in enumerate(events) if e["type"] == "sources")
    # Expression triggers immediately before waiting for concurrent research results
    assert expr_idx < src_idx
    assert events[expr_idx]["expressions"] == ["curious idle"]
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Ini hasil riset paralelnya!"


@pytest.mark.asyncio
async def test_brain_empty_tool_followup_runs_clean_fallback_stream():
    brain = AuraBrain()
    round_calls = []

    async def fake_stream_round(client, llm_cfg, oai_messages, tools=None, tool_choice="auto"):
        round_calls.append({"tools": tools, "tool_choice": tool_choice, "msg_count": len(oai_messages)})
        idx = len(round_calls)
        if idx == 1:
            # Round 0: LLM invokes expression tool twice with empty content (Turn 2 bug repro)
            yield {
                "kind": "tool_calls",
                "tool_calls": [
                    {
                        "id": "call_e1",
                        "type": "function",
                        "function": {"name": "set_avatar_expression", "arguments": '{"expressions":["curious idle"]}'},
                    },
                    {
                        "id": "call_e2",
                        "type": "function",
                        "function": {"name": "set_avatar_expression", "arguments": '{"expressions":["shadow"]}'},
                    },
                ],
            }
        elif idx == 2:
            # Round 1: provider returns empty content even with tool_choice="none"
            assert tools is not None
            assert tool_choice == "none"
            return
        else:
            # Fallback clean stream (no tool messages, tools=None) produces real reply
            assert tools is None
            yield {"kind": "delta", "text": "Untuk domain oil and gas, mulai dari RAG dulu ya!"}

    with (
        patch.object(
            brain,
            "_prepare_context",
            new=AsyncMock(
                return_value=(
                    "Fine tuning atau RAG untuk oil and gas?",
                    "default",
                    "Raygama",
                    "voice",
                    [
                        {"role": "system", "content": "sys"},
                        {"role": "user", "content": "Fine tuning atau RAG untuk oil and gas?"},
                    ],
                    [],
                )
            ),
        ),
        patch(
            "core.brain.graph._get_llm_config",
            new=AsyncMock(
                return_value={
                    "api_key": "test-key",
                    "base_url": "https://openrouter.ai/api/v1",
                    "headers": {},
                    "model": "deepseek/deepseek-v4.1-flash-1017",
                    "temperature": 0.7,
                }
            ),
        ),
        patch("core.brain.graph._stream_completion_round", new=fake_stream_round),
    ):
        events = [ev async for ev in brain.astream({"messages": [{"role": "user", "content": "RAG?"}], "mode": "voice"})]

    spoken = "".join(e["text"] for e in events if e["type"] == "token")
    assert "RAG dulu" in spoken
    assert len(round_calls) == 3


@pytest.mark.asyncio
async def test_brain_emits_ordered_expression_sequence_with_cues():
    brain = AuraBrain()

    async def fake_stream_round(client, llm_cfg, oai_messages, tools=None, tool_choice="auto"):
        yield {
            "kind": "tool_calls",
            "tool_calls": [
                {
                    "id": "call_seq_1",
                    "type": "function",
                    "function": {
                        "name": "set_avatar_expression",
                        "arguments": (
                            '{"sequence": ['
                            '{"expressions": ["pupil_shrink"], "duration": 3.0, "cue": "hantu"},'
                            '{"expressions": ["sad"], "duration": 3.5, "cue": "ditolak"},'
                            '{"expressions": ["smile"], "duration": 4.5, "cue": "keterima"}'
                            ']}'
                        ),
                    },
                }
            ],
        }
        yield {"kind": "delta", "text": "Kaget ada hantu! Sedih paper ditolak. Akhirnya keterima!"}

    with (
        patch.object(
            brain,
            "_prepare_context",
            new=AsyncMock(
                return_value=(
                    "Ceritain 3 emosi dong",
                    "default",
                    "daffa",
                    "voice",
                    [{"role": "system", "content": "sys"}, {"role": "user", "content": "Ceritain 3 emosi dong"}],
                    [],
                )
            ),
        ),
        patch(
            "core.brain.graph._get_llm_config",
            new=AsyncMock(
                return_value={
                    "api_key": "test-key",
                    "base_url": "https://openrouter.ai/api/v1",
                    "headers": {},
                    "model": "deepseek/deepseek-v4.1-flash-1017",
                    "temperature": 0.7,
                }
            ),
        ),
        patch("core.brain.graph._stream_completion_round", new=fake_stream_round),
    ):
        events = [ev async for ev in brain.astream({"messages": [{"role": "user", "content": "3 emosi"}], "mode": "voice"})]

    expr_events = [e for e in events if e["type"] == "expression"]
    assert len(expr_events) == 3
    assert expr_events[0]["expressions"] == ["pupil_shrink"]
    assert expr_events[0]["cue"] == "hantu"
    assert expr_events[1]["expressions"] == ["sad"]
    assert expr_events[1]["cue"] == "ditolak"
    assert expr_events[2]["expressions"] == ["smile"]
    assert expr_events[2]["cue"] == "keterima"


@pytest.mark.asyncio
async def test_brain_text_mode_excludes_avatar_expression_tool():
    brain = AuraBrain()
    seen_tool_names: list[str] = []

    async def fake_stream_round(client, llm_cfg, oai_messages, tools=None, tool_choice="auto"):
        for t in tools or []:
            seen_tool_names.append(t["function"]["name"])
        yield {"kind": "delta", "text": "Halo! Ada yang bisa Aura bantu?"}

    with (
        patch.object(
            brain,
            "_prepare_context",
            new=AsyncMock(
                return_value=(
                    "Halo Aura",
                    "default",
                    "daffa",
                    "text",
                    [{"role": "system", "content": "sys"}, {"role": "user", "content": "Halo Aura"}],
                    [],
                )
            ),
        ),
        patch(
            "core.brain.graph._get_llm_config",
            new=AsyncMock(
                return_value={
                    "api_key": "test-key",
                    "base_url": "https://openrouter.ai/api/v1",
                    "headers": {},
                    "model": "deepseek/deepseek-v4.1-flash-1017",
                    "temperature": 0.7,
                }
            ),
        ),
        patch("core.brain.graph._stream_completion_round", new=fake_stream_round),
    ):
        events = [ev async for ev in brain.astream({"messages": [{"role": "user", "content": "Halo Aura"}], "mode": "text"})]

    assert "set_avatar_expression" not in seen_tool_names
    assert "web_search" in seen_tool_names
    assert not any(e["type"] == "expression" for e in events)
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Halo! Ada yang bisa Aura bantu?"
