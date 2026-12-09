from __future__ import annotations

import asyncio
import logging
import os
from typing import List, Optional
from uuid import UUID

from dotenv import load_dotenv

from core.models.database import Conversation, Message
from core.services.db import db
from core.services.embeddings import get_embeddings

load_dotenv()
logger = logging.getLogger(__name__)


def _token_jaccard(a: str, b: str) -> float:
    sa = {t for t in a.lower().split() if len(t) >= 2}
    sb = {t for t in b.lower().split() if len(t) >= 2}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


class MemoryService:
    """
    Robust hybrid memory & conversation persistence service.
    Defaults to local SQLite (via `core.services.db`) with optional
    PostgreSQL or Supabase opt-in.
    """

    def __init__(self):
        self.db = db
        self.embeddings = get_embeddings()
        if not self.embeddings:
            logger.info("MemoryService: No embedding provider configured; using FTS5 + recency hybrid search.")

    async def _run(self, fn, *args, **kwargs):
        return await asyncio.to_thread(fn, *args, **kwargs)

    async def _embed(self, text: str) -> Optional[list[float]]:
        if not self.embeddings or not text.strip():
            return None
        try:
            return await self.embeddings.aembed_query(text)
        except Exception as e:
            logger.debug(f"Embedding skipped: {e}")
            return None

    # ── Conversations ──────────────────────────────────────────────────────────
    async def create_conversation(self, title: str = "New Conversation") -> UUID | None:
        try:
            row = await self._run(self.db.create_conversation, title)
            return UUID(row["id"])
        except Exception as e:
            logger.error(f"MemoryService.create_conversation error: {e}")
            return None

    async def list_conversations(self, exclude_voice: bool = True, limit: int = 50) -> list[dict]:
        try:
            return await self._run(self.db.list_conversations, exclude_voice, limit)
        except Exception as e:
            logger.error(f"MemoryService.list_conversations error: {e}")
            return []

    async def get_conversation(self, conversation_id: UUID | str) -> Conversation | None:
        try:
            row = await self._run(self.db.get_conversation, str(conversation_id))
            return Conversation(**row) if row else None
        except Exception as e:
            logger.error(f"MemoryService.get_conversation error: {e}")
            return None

    async def update_conversation(
        self,
        conversation_id: UUID | str,
        *,
        title: Optional[str] = None,
        summary: Optional[str] = None,
    ) -> Optional[dict]:
        try:
            return await self._run(
                self.db.update_conversation, str(conversation_id), title=title, summary=summary
            )
        except Exception as e:
            logger.error(f"MemoryService.update_conversation error: {e}")
            return None

    async def delete_conversation(self, conversation_id: UUID | str) -> bool:
        try:
            return await self._run(self.db.delete_conversation, str(conversation_id))
        except Exception as e:
            logger.error(f"MemoryService.delete_conversation error: {e}")
            return False

    async def get_conversation_summary(self, conversation_id: UUID | str) -> str:
        try:
            row = await self._run(self.db.get_conversation, str(conversation_id))
            return (row or {}).get("summary") or ""
        except Exception:
            return ""

    async def get_or_create_conversation(self, identity: str, title: str = "Voice Session") -> UUID | None:
        try:
            pointers = await self._run(
                self.db.list_memories,
                identity=identity,
                memory_type="session_pointer",
                limit=1,
            )
            if pointers:
                cid = pointers[0]["content"]
                existing = await self._run(self.db.get_conversation, cid)
                if existing:
                    return UUID(cid)

            new_id = await self.create_conversation(title=f"{title}: {identity}")
            if not new_id:
                return None

            await self._run(
                self.db.insert_memory,
                content=str(new_id),
                identity=identity,
                memory_type="session_pointer",
                category="session",
                importance=0.1,
                metadata={"type": "session_pointer", "identity": identity},
            )
            return new_id
        except Exception as e:
            logger.error(f"MemoryService.get_or_create_conversation error: {e}")
            return None

    # ── Messages ───────────────────────────────────────────────────────────────
    async def add_interaction(
        self,
        conversation_id: UUID | str,
        user_text: str,
        assistant_text: str | None,
        user_emotion: str = "neutral",
        assistant_emotion: str = "neutral",
        sources: Optional[list[dict]] = None,
    ) -> None:
        msgs = []
        if user_text:
            msgs.append({"role": "user", "content": user_text, "emotion": user_emotion})
        if assistant_text:
            msgs.append(
                {
                    "role": "aura",
                    "content": assistant_text,
                    "emotion": assistant_emotion,
                    "sources": sources or [],
                }
            )
        if msgs:
            await self._run(self.db.add_messages, str(conversation_id), msgs)

    async def batch_add_messages(self, conversation_id: UUID | str, messages: list[dict]) -> None:
        if not messages:
            return
        await self._run(self.db.add_messages, str(conversation_id), messages)

    async def get_history(self, conversation_id: UUID | str, n: int = 30) -> List[dict]:
        if n <= 0:
            return []
        try:
            rows = await self._run(self.db.get_messages, str(conversation_id), n)
            return [
                {
                    "role": "assistant" if r["role"] == "aura" else r["role"],
                    "content": r["content"],
                    "emotion": r.get("emotion", "neutral"),
                    "sources": r.get("sources", []),
                    "created_at": r.get("created_at"),
                }
                for r in rows
            ]
        except Exception as e:
            logger.error(f"MemoryService.get_history error: {e}")
            return []

    async def get_last_n_message(self, conversation_id: UUID | str, n: int) -> List[Message]:
        rows = await self._run(self.db.get_messages, str(conversation_id), n)
        return [
            Message(
                id=UUID(r["id"]),
                conversation_id=UUID(r["conversation_id"]),
                role=r["role"],
                content=r["content"],
                emotion=r.get("emotion", "neutral"),
            )
            for r in rows
        ]

    async def get_summary(self, conversation_id: UUID | str, n: int = 20) -> List[Message]:
        return await self.get_last_n_message(conversation_id, n)

    async def clear_conversation(self, conversation_id: UUID | str) -> None:
        await self._run(self.db.clear_messages, str(conversation_id))

    # ── Structured Memories & Hybrid Retrieval ─────────────────────────────────
    async def store(
        self,
        text: str,
        metadata: Optional[dict] = None,
        *,
        identity: Optional[str] = None,
        memory_type: str = "episode",
        category: str = "general",
        importance: float = 0.6,
    ) -> Optional[dict]:
        if not text or not text.strip():
            return None
        meta = dict(metadata or {})
        ident = identity or meta.get("identity") or "anonymous"
        mtype = meta.get("type") or memory_type
        cat = meta.get("category") or category
        vector = await self._embed(text.strip())
        return await self._run(
            self.db.insert_memory,
            content=text.strip(),
            identity=ident,
            memory_type=mtype,
            category=cat,
            importance=importance,
            embedding=vector,
            metadata=meta,
        )

    async def upsert_fact(
        self,
        *,
        identity: str,
        fact: str,
        category: str = "general",
        importance: float = 0.7,
        conversation_id: Optional[str] = None,
    ) -> dict:
        """
        Insert a structured fact, or update an existing near-duplicate fact for the
        same identity/category so long-term memory stays concise and contradiction-free.
        """
        clean_fact = fact.strip()
        existing = await self._run(
            self.db.list_memories,
            identity=identity,
            memory_type="fact",
            limit=100,
        )

        best_match = None
        best_sim = 0.0
        for item in existing:
            sim = _token_jaccard(clean_fact, item["content"])
            if item.get("category") == category:
                sim += 0.1
            if sim > best_sim:
                best_sim = sim
                best_match = item

        vector = await self._embed(clean_fact)
        meta = {"type": "fact", "identity": identity, "category": category}
        if conversation_id:
            meta["conversation_id"] = str(conversation_id)

        if best_match and best_sim >= 0.55:
            updated = await self._run(
                self.db.update_memory,
                best_match["id"],
                content=clean_fact,
                category=category,
                importance=max(float(best_match.get("importance", 0.6)), importance),
                embedding=vector,
                metadata=meta,
            )
            logger.info(f"Memory updated (dedup sim={best_sim:.2f}) for '{identity}': {clean_fact[:50]}")
            return updated or best_match

        created = await self._run(
            self.db.insert_memory,
            content=clean_fact,
            identity=identity,
            memory_type="fact",
            category=category,
            importance=importance,
            embedding=vector,
            metadata=meta,
        )
        logger.info(f"Memory stored for '{identity}' [{category}]: {clean_fact[:50]}")
        return created

    async def search(
        self,
        query: str,
        limit: int = 5,
        *,
        identity: Optional[str] = None,
    ) -> list[str]:
        if not query or not query.strip():
            return []
        vector = await self._embed(query.strip())
        rows = await self._run(
            self.db.search_memories_hybrid,
            query.strip(),
            query_embedding=vector,
            identity=identity,
            limit=limit,
        )
        return [f"[{r.get('category', 'general')}] {r['content']}" for r in rows]

    async def search_detailed(
        self,
        query: str,
        limit: int = 5,
        *,
        identity: Optional[str] = None,
    ) -> list[dict]:
        if not query or not query.strip():
            return []
        vector = await self._embed(query.strip())
        return await self._run(
            self.db.search_memories_hybrid,
            query.strip(),
            query_embedding=vector,
            identity=identity,
            limit=limit,
        )

    async def list_memories(
        self,
        *,
        identity: Optional[str] = None,
        memory_type: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict]:
        rows = await self._run(
            self.db.list_memories,
            identity=identity,
            memory_type=memory_type,
            limit=limit,
        )
        return [r for r in rows if r.get("memory_type") != "session_pointer"]

    async def delete_memory(self, memory_id: str) -> bool:
        return await self._run(self.db.delete_memory, memory_id)

    async def get_long_term_memories(self, identity: str, limit: int = 15) -> str:
        try:
            rows = await self._run(
                self.db.list_memories,
                identity=identity,
                memory_type="fact",
                limit=limit,
            )
            if not rows:
                # Backward compatibility with legacy user_facts rows
                rows = await self._run(
                    self.db.list_memories,
                    identity=identity,
                    memory_type="user_facts",
                    limit=limit,
                )
            if not rows:
                return ""
            return "\n".join(f"- [{r.get('category', 'general')}] {r['content']}" for r in rows)
        except Exception as e:
            logger.error(f"MemoryService.get_long_term_memories error: {e}")
            return ""

    async def save_long_term_memory(
        self, identity: str, facts: str, conversation_id: str | None = None
    ) -> None:
        if not facts or not facts.strip():
            return
        for line in facts.strip().splitlines():
            clean = line.strip().lstrip("-•* ").strip()
            if clean and clean != "NO_FACTS":
                await self.upsert_fact(
                    identity=identity,
                    fact=clean,
                    category="general",
                    importance=0.7,
                    conversation_id=conversation_id,
                )


memory_service = MemoryService()
