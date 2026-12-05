"""Optional PostgreSQL opt-in backend via SQLAlchemy (`DB_BACKEND=postgres` + `DATABASE_URL`)."""
from __future__ import annotations

import json
import logging
from typing import Any, Optional
from uuid import uuid4

from core.services.db_common import (
    API_KEY_COLUMNS,
    DEFAULT_MODEL,
    SETTINGS_COLUMNS,
    cosine_similarity,
    utc_now,
)

logger = logging.getLogger(__name__)


class PostgresBackend:
    backend_name = "postgres"

    def __init__(self, database_url: str):
        from sqlalchemy import create_engine, text

        self._engine = create_engine(database_url, pool_pre_ping=True)
        self._text = text
        self._init_schema()
        logger.info("Database initialized: PostgreSQL")

    def _init_schema(self) -> None:
        ddl = [
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New Conversation',
                summary TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                emotion TEXT NOT NULL DEFAULT 'neutral',
                sources_json TEXT DEFAULT '[]',
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                identity TEXT NOT NULL DEFAULT 'anonymous',
                memory_type TEXT NOT NULL DEFAULT 'fact',
                category TEXT NOT NULL DEFAULT 'general',
                content TEXT NOT NULL,
                importance DOUBLE PRECISION NOT NULL DEFAULT 0.6,
                embedding_json TEXT,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS personality_settings (
                id INTEGER PRIMARY KEY,
                system_prompt TEXT,
                model TEXT NOT NULL DEFAULT '{DEFAULT_MODEL}',
                provider TEXT NOT NULL DEFAULT 'openrouter',
                temperature DOUBLE PRECISION NOT NULL DEFAULT 0.7,
                language TEXT NOT NULL DEFAULT 'id',
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY,
                openrouter_api_key TEXT,
                firecrawl_api_key TEXT,
                firecrawl_base_url TEXT,
                semantic_scholar_api_key TEXT,
                deepgram_api_key TEXT,
                cartesia_api_key TEXT,
                groq_api_key TEXT,
                ollama_base_url TEXT DEFAULT 'http://localhost:11434',
                livekit_url TEXT,
                livekit_api_key TEXT,
                livekit_api_secret TEXT,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                content TEXT NOT NULL,
                embedding_json TEXT,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS system_logs (
                id SERIAL PRIMARY KEY,
                level TEXT NOT NULL DEFAULT 'INFO',
                source TEXT NOT NULL DEFAULT 'ai-service',
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
        ]
        now = utc_now()
        with self._engine.begin() as conn:
            for stmt in ddl:
                conn.execute(self._text(stmt))
            conn.execute(
                self._text(
                    "INSERT INTO personality_settings (id, updated_at) VALUES (1, :now) ON CONFLICT (id) DO NOTHING"
                ),
                {"now": now},
            )
            conn.execute(
                self._text(
                    "INSERT INTO api_keys (id, updated_at) VALUES (1, :now) ON CONFLICT (id) DO NOTHING"
                ),
                {"now": now},
            )

    def create_conversation(self, title: str = "New Conversation") -> dict:
        cid, now = str(uuid4()), utc_now()
        with self._engine.begin() as conn:
            conn.execute(
                self._text(
                    "INSERT INTO conversations (id, title, summary, created_at, updated_at) VALUES (:id, :title, '', :now, :now)"
                ),
                {"id": cid, "title": title, "now": now},
            )
        return {"id": cid, "title": title, "summary": "", "created_at": now, "updated_at": now}

    def list_conversations(self, exclude_voice: bool = True, limit: int = 50) -> list[dict]:
        sql = (
            "SELECT * FROM conversations WHERE title NOT LIKE 'Voice Session%' ORDER BY updated_at DESC LIMIT :lim"
            if exclude_voice
            else "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT :lim"
        )
        with self._engine.connect() as conn:
            return [dict(r) for r in conn.execute(self._text(sql), {"lim": limit}).mappings().all()]

    def get_conversation(self, conversation_id: str) -> Optional[dict]:
        with self._engine.connect() as conn:
            row = conn.execute(
                self._text("SELECT * FROM conversations WHERE id = :id"), {"id": str(conversation_id)}
            ).mappings().first()
        return dict(row) if row else None

    def update_conversation(
        self, conversation_id: str, *, title: Optional[str] = None, summary: Optional[str] = None
    ) -> Optional[dict]:
        params: dict[str, Any] = {"id": str(conversation_id), "now": utc_now()}
        sets = ["updated_at = :now"]
        if title is not None:
            sets.append("title = :title")
            params["title"] = title
        if summary is not None:
            sets.append("summary = :summary")
            params["summary"] = summary
        with self._engine.begin() as conn:
            conn.execute(self._text(f"UPDATE conversations SET {', '.join(sets)} WHERE id = :id"), params)
        return self.get_conversation(conversation_id)

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._engine.begin() as conn:
            res = conn.execute(
                self._text("DELETE FROM conversations WHERE id = :id"), {"id": str(conversation_id)}
            )
            return res.rowcount > 0

    def add_messages(self, conversation_id: str, messages: list[dict]) -> list[dict]:
        if not messages:
            return []
        cid, now = str(conversation_id), utc_now()
        created = []
        with self._engine.begin() as conn:
            conn.execute(
                self._text(
                    "INSERT INTO conversations (id, title, summary, created_at, updated_at) "
                    "VALUES (:id, 'New Conversation', '', :now, :now) ON CONFLICT (id) DO NOTHING"
                ),
                {"id": cid, "now": now},
            )
            for m in messages:
                mid, ts = str(uuid4()), utc_now()
                role = "aura" if m.get("role") == "assistant" else m.get("role", "user")
                sources = m.get("sources") or []
                conn.execute(
                    self._text(
                        "INSERT INTO messages (id, conversation_id, role, content, emotion, sources_json, created_at) "
                        "VALUES (:id, :cid, :role, :content, :emotion, :sources, :ts)"
                    ),
                    {
                        "id": mid,
                        "cid": cid,
                        "role": role,
                        "content": m.get("content", ""),
                        "emotion": m.get("emotion", "neutral"),
                        "sources": json.dumps(sources, ensure_ascii=False),
                        "ts": ts,
                    },
                )
                created.append(
                    {
                        "id": mid,
                        "conversation_id": cid,
                        "role": role,
                        "content": m.get("content", ""),
                        "emotion": m.get("emotion", "neutral"),
                        "sources": sources,
                        "created_at": ts,
                    }
                )
            conn.execute(
                self._text("UPDATE conversations SET updated_at = :now WHERE id = :cid"),
                {"now": utc_now(), "cid": cid},
            )
        return created

    def get_messages(self, conversation_id: str, limit: int = 50) -> list[dict]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                self._text(
                    "SELECT * FROM (SELECT * FROM messages WHERE conversation_id = :cid "
                    "ORDER BY created_at DESC LIMIT :lim) sub ORDER BY created_at ASC"
                ),
                {"cid": str(conversation_id), "lim": limit},
            ).mappings().all()
        out = []
        for r in rows:
            d = dict(r)
            d["sources"] = json.loads(d.pop("sources_json", "[]") or "[]")
            out.append(d)
        return out

    def clear_messages(self, conversation_id: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(self._text("DELETE FROM messages WHERE conversation_id = :cid"), {"cid": str(conversation_id)})

    def insert_memory(
        self,
        *,
        content: str,
        identity: str = "anonymous",
        memory_type: str = "fact",
        category: str = "general",
        importance: float = 0.6,
        embedding: Optional[list[float]] = None,
        metadata: Optional[dict] = None,
    ) -> dict:
        mid, now = str(uuid4()), utc_now()
        with self._engine.begin() as conn:
            conn.execute(
                self._text(
                    "INSERT INTO memories (id, identity, memory_type, category, content, importance, embedding_json, metadata_json, created_at, updated_at) "
                    "VALUES (:id, :ident, :mtype, :cat, :content, :imp, :emb, :meta, :now, :now)"
                ),
                {
                    "id": mid,
                    "ident": identity,
                    "mtype": memory_type,
                    "cat": category,
                    "content": content,
                    "imp": importance,
                    "emb": json.dumps(embedding) if embedding else None,
                    "meta": json.dumps(metadata or {}, ensure_ascii=False),
                    "now": now,
                },
            )
        return {
            "id": mid,
            "identity": identity,
            "memory_type": memory_type,
            "category": category,
            "content": content,
            "importance": importance,
            "metadata": metadata or {},
            "created_at": now,
            "updated_at": now,
        }

    def update_memory(
        self,
        memory_id: str,
        *,
        content: Optional[str] = None,
        category: Optional[str] = None,
        importance: Optional[float] = None,
        embedding: Optional[list[float]] = None,
        metadata: Optional[dict] = None,
    ) -> Optional[dict]:
        existing = self.get_memory(memory_id)
        if not existing:
            return None
        params: dict[str, Any] = {
            "id": str(memory_id),
            "content": content if content is not None else existing["content"],
            "category": category if category is not None else existing["category"],
            "importance": importance if importance is not None else existing["importance"],
            "meta": json.dumps(metadata if metadata is not None else existing["metadata"], ensure_ascii=False),
            "now": utc_now(),
        }
        sets = ["content = :content", "category = :category", "importance = :importance", "metadata_json = :meta", "updated_at = :now"]
        if embedding is not None:
            sets.append("embedding_json = :emb")
            params["emb"] = json.dumps(embedding)
        with self._engine.begin() as conn:
            conn.execute(self._text(f"UPDATE memories SET {', '.join(sets)} WHERE id = :id"), params)
        return self.get_memory(memory_id)

    def get_memory(self, memory_id: str) -> Optional[dict]:
        with self._engine.connect() as conn:
            row = conn.execute(
                self._text("SELECT * FROM memories WHERE id = :id"), {"id": str(memory_id)}
            ).mappings().first()
        if not row:
            return None
        d = dict(row)
        d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
        d.pop("embedding_json", None)
        return d

    def delete_memory(self, memory_id: str) -> bool:
        with self._engine.begin() as conn:
            return conn.execute(self._text("DELETE FROM memories WHERE id = :id"), {"id": str(memory_id)}).rowcount > 0

    def list_memories(
        self, *, identity: Optional[str] = None, memory_type: Optional[str] = None, limit: int = 50
    ) -> list[dict]:
        clauses, params = [], {"lim": limit}
        if identity:
            clauses.append("identity = :ident")
            params["ident"] = identity
        if memory_type:
            clauses.append("memory_type = :mtype")
            params["mtype"] = memory_type
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._engine.connect() as conn:
            rows = conn.execute(
                self._text(f"SELECT * FROM memories {where} ORDER BY importance DESC, updated_at DESC LIMIT :lim"),
                params,
            ).mappings().all()
        out = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
            d.pop("embedding_json", None)
            out.append(d)
        return out

    def search_memories_hybrid(
        self,
        query: str,
        *,
        query_embedding: Optional[list[float]] = None,
        identity: Optional[str] = None,
        memory_types: Optional[list[str]] = None,
        limit: int = 5,
    ) -> list[dict]:
        clauses, params = ["memory_type != 'session_pointer'"], {}
        if identity:
            clauses.append("(identity = :ident OR identity = 'global')")
            params["ident"] = identity
        with self._engine.connect() as conn:
            rows = conn.execute(
                self._text(f"SELECT * FROM memories WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC LIMIT 200"),
                params,
            ).mappings().all()
        tokens = [t.lower() for t in query.split() if len(t) >= 2]
        scored = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
            emb_raw = d.pop("embedding_json", None)
            emb = json.loads(emb_raw) if emb_raw else None
            vec = max(0.0, cosine_similarity(query_embedding, emb)) if (query_embedding and emb) else 0.0
            kw = (sum(1 for t in tokens if t in d["content"].lower()) / len(tokens)) if tokens else 0.0
            score = (
                0.6 * vec + 0.25 * kw + 0.15 * float(d.get("importance", 0.6))
                if (query_embedding and emb)
                else 0.7 * kw + 0.3 * float(d.get("importance", 0.6))
            )
            d["score"] = round(score, 4)
            if score > 0.12:
                scored.append((score, d))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [d for _, d in scored[:limit]]

    def get_settings(self) -> dict:
        with self._engine.connect() as conn:
            row = conn.execute(self._text("SELECT * FROM personality_settings WHERE id = 1")).mappings().first()
        return dict(row) if row else {}

    def update_settings(self, patch: dict) -> dict:
        clean = {k: v for k, v in patch.items() if k in SETTINGS_COLUMNS}
        if not clean:
            return self.get_settings()
        clean["updated_at"] = utc_now()
        sets = [f"{k} = :{k}" for k in clean]
        with self._engine.begin() as conn:
            conn.execute(self._text(f"UPDATE personality_settings SET {', '.join(sets)} WHERE id = 1"), clean)
        return self.get_settings()

    def get_api_keys(self) -> dict:
        with self._engine.connect() as conn:
            row = conn.execute(self._text("SELECT * FROM api_keys WHERE id = 1")).mappings().first()
        return dict(row) if row else {}

    def update_api_keys(self, patch: dict) -> dict:
        clean = {k: v for k, v in patch.items() if k in API_KEY_COLUMNS}
        if not clean:
            return self.get_api_keys()
        clean["updated_at"] = utc_now()
        sets = [f"{k} = :{k}" for k in clean]
        with self._engine.begin() as conn:
            conn.execute(self._text(f"UPDATE api_keys SET {', '.join(sets)} WHERE id = 1"), clean)
        return self.get_api_keys()

    def insert_documents(self, docs: list[dict]) -> int:
        if not docs:
            return 0
        now = utc_now()
        with self._engine.begin() as conn:
            for d in docs:
                conn.execute(
                    self._text(
                        "INSERT INTO documents (id, source, content, embedding_json, metadata_json, created_at) "
                        "VALUES (:id, :src, :content, :emb, :meta, :now)"
                    ),
                    {
                        "id": str(uuid4()),
                        "src": d.get("source", "unknown"),
                        "content": d.get("content", ""),
                        "emb": json.dumps(d["embedding"]) if d.get("embedding") else None,
                        "meta": json.dumps(d.get("metadata") or {}, ensure_ascii=False),
                        "now": now,
                    },
                )
        return len(docs)

    def list_document_sources(self) -> list[dict]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                self._text(
                    "SELECT source, COUNT(*) AS chunks, MIN(created_at) AS created_at "
                    "FROM documents GROUP BY source ORDER BY created_at DESC"
                )
            ).mappings().all()
        return [dict(r) for r in rows]

    def delete_document_source(self, source: str) -> int:
        with self._engine.begin() as conn:
            return conn.execute(self._text("DELETE FROM documents WHERE source = :s"), {"s": source}).rowcount

    def search_documents(
        self, query: str, *, query_embedding: Optional[list[float]] = None, limit: int = 3
    ) -> list[dict]:
        with self._engine.connect() as conn:
            rows = conn.execute(self._text("SELECT * FROM documents LIMIT 500")).mappings().all()
        tokens = [t.lower() for t in query.split() if len(t) >= 2]
        scored = []
        for r in rows:
            d = dict(r)
            emb_raw = d.pop("embedding_json", None)
            emb = json.loads(emb_raw) if emb_raw else None
            vec = cosine_similarity(query_embedding, emb) if (query_embedding and emb) else 0.0
            kw = (sum(1 for t in tokens if t in d["content"].lower()) / len(tokens)) if tokens else 0.0
            score = (0.7 * vec + 0.3 * kw) if (query_embedding and emb) else kw
            if score > 0.05:
                scored.append((score, d))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [d for _, d in scored[:limit]]

    def add_log(self, message: str, level: str = "INFO", source: str = "ai-service") -> None:
        with self._engine.begin() as conn:
            conn.execute(
                self._text("INSERT INTO system_logs (level, source, message, created_at) VALUES (:l, :s, :m, :now)"),
                {"l": level, "s": source, "m": message, "now": utc_now()},
            )

    def list_logs(self, limit: int = 100) -> list[dict]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                self._text("SELECT * FROM system_logs ORDER BY id DESC LIMIT :lim"), {"lim": limit}
            ).mappings().all()
        return [dict(r) for r in rows]

    def get_stats(self) -> dict:
        with self._engine.connect() as conn:
            msg_count = conn.execute(self._text("SELECT COUNT(*) FROM messages")).scalar() or 0
            convo_count = conn.execute(self._text("SELECT COUNT(*) FROM conversations")).scalar() or 0
            mem_count = conn.execute(
                self._text("SELECT COUNT(*) FROM memories WHERE memory_type != 'session_pointer'")
            ).scalar() or 0
            doc_count = conn.execute(self._text("SELECT COUNT(DISTINCT source) FROM documents")).scalar() or 0
        return {
            "backend": self.backend_name,
            "messages": int(msg_count),
            "conversations": int(convo_count),
            "memories": int(mem_count),
            "documents": int(doc_count),
        }
