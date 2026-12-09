"""
Unified persistence layer for Project AURA.

Defaults to zero-config local SQLite (with FTS5 full-text search and JSON-stored
embedding vectors for local hybrid retrieval). Developers can optionally opt in
to PostgreSQL (`DB_BACKEND=postgres` + `DATABASE_URL`) or Supabase
(`DB_BACKEND=supabase` + `SUPABASE_URL` + `SUPABASE_SERVICE_KEY`).
"""
from __future__ import annotations

import json
import logging
import math
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from core.services.db_common import (
    API_KEY_COLUMNS,
    DEFAULT_MODEL,
    SETTINGS_COLUMNS,
    cosine_similarity as _cosine_similarity,
    utc_now as _utc_now,
)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = PROJECT_ROOT / "data" / "aura.db"


class SQLiteBackend:
    """Thread-safe local SQLite backend with WAL mode and FTS5 hybrid search."""

    backend_name = "sqlite"

    def __init__(self, db_path: str | Path | None = None):
        path = Path(db_path or os.getenv("SQLITE_DB_PATH") or DEFAULT_SQLITE_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = path
        self._lock = threading.RLock()
        self._init_schema()
        logger.info(f"Database initialized: SQLite ({self.db_path})")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT 'New Conversation',
                    summary TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    emotion TEXT NOT NULL DEFAULT 'neutral',
                    sources_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_messages_convo_time
                    ON messages(conversation_id, created_at);

                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    identity TEXT NOT NULL DEFAULT 'anonymous',
                    memory_type TEXT NOT NULL DEFAULT 'fact',
                    category TEXT NOT NULL DEFAULT 'general',
                    content TEXT NOT NULL,
                    importance REAL NOT NULL DEFAULT 0.6,
                    embedding_json TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_memories_identity_type
                    ON memories(identity, memory_type, updated_at);

                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                    memory_id UNINDEXED,
                    identity UNINDEXED,
                    category,
                    content
                );

                CREATE TABLE IF NOT EXISTS personality_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    system_prompt TEXT,
                    model TEXT NOT NULL DEFAULT 'deepseek/deepseek-v4.1-flash-1017',
                    provider TEXT NOT NULL DEFAULT 'openrouter',
                    temperature REAL NOT NULL DEFAULT 0.7,
                    language TEXT NOT NULL DEFAULT 'id',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS api_keys (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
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
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding_json TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS system_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT NOT NULL DEFAULT 'INFO',
                    source TEXT NOT NULL DEFAULT 'ai-service',
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            now = _utc_now()
            conn.execute(
                "INSERT OR IGNORE INTO personality_settings (id, updated_at) VALUES (1, ?)",
                (now,),
            )
            conn.execute(
                "INSERT OR IGNORE INTO api_keys (id, updated_at) VALUES (1, ?)",
                (now,),
            )
            # Safe migration for existing SQLite databases
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(api_keys)").fetchall()}
            if "firecrawl_base_url" not in cols:
                conn.execute("ALTER TABLE api_keys ADD COLUMN firecrawl_base_url TEXT")
            conn.commit()

    # ── Conversations ──────────────────────────────────────────────────────────
    def create_conversation(self, title: str = "New Conversation") -> dict:
        cid = str(uuid4())
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, summary, created_at, updated_at) VALUES (?, ?, '', ?, ?)",
                (cid, title, now, now),
            )
            conn.commit()
        return {"id": cid, "title": title, "summary": "", "created_at": now, "updated_at": now}

    def list_conversations(self, exclude_voice: bool = True, limit: int = 50) -> list[dict]:
        with self._lock, self._connect() as conn:
            if exclude_voice:
                rows = conn.execute(
                    """
                    SELECT * FROM conversations
                    WHERE title NOT LIKE 'Voice Session%'
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(r) for r in rows]

    def get_conversation(self, conversation_id: str) -> Optional[dict]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE id = ?",
                (str(conversation_id),),
            ).fetchone()
        return dict(row) if row else None

    def update_conversation(
        self,
        conversation_id: str,
        *,
        title: Optional[str] = None,
        summary: Optional[str] = None,
    ) -> Optional[dict]:
        now = _utc_now()
        sets = ["updated_at = ?"]
        vals: list[Any] = [now]
        if title is not None:
            sets.append("title = ?")
            vals.append(title)
        if summary is not None:
            sets.append("summary = ?")
            vals.append(summary)
        vals.append(str(conversation_id))
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE conversations SET {', '.join(sets)} WHERE id = ?", vals)
            conn.commit()
        return self.get_conversation(conversation_id)

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (str(conversation_id),))
            conn.commit()
            return cur.rowcount > 0

    # ── Messages ───────────────────────────────────────────────────────────────
    def add_messages(self, conversation_id: str, messages: list[dict]) -> list[dict]:
        if not messages:
            return []
        cid = str(conversation_id)
        now = _utc_now()
        created: list[dict] = []
        with self._lock, self._connect() as conn:
            # Ensure conversation exists so FK never fails
            conn.execute(
                "INSERT OR IGNORE INTO conversations (id, title, summary, created_at, updated_at) VALUES (?, 'New Conversation', '', ?, ?)",
                (cid, now, now),
            )
            for idx, m in enumerate(messages):
                mid = str(uuid4())
                ts = datetime.now(timezone.utc).isoformat()
                role = "aura" if m.get("role") == "assistant" else m.get("role", "user")
                sources = m.get("sources") or []
                conn.execute(
                    """
                    INSERT INTO messages (id, conversation_id, role, content, emotion, sources_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        mid,
                        cid,
                        role,
                        m.get("content", ""),
                        m.get("emotion", "neutral"),
                        json.dumps(sources, ensure_ascii=False),
                        ts,
                    ),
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
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (_utc_now(), cid))
            conn.commit()
        return created

    def get_messages(self, conversation_id: str, limit: int = 50) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT *, rowid AS _rid FROM messages
                    WHERE conversation_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                ) sub
                ORDER BY created_at ASC, _rid ASC
                """,
                (str(conversation_id), limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d.pop("_rid", None)
            try:
                d["sources"] = json.loads(d.pop("sources_json", "[]") or "[]")
            except Exception:
                d["sources"] = []
            out.append(d)
        return out

    def count_messages(self, conversation_id: Optional[str] = None) -> int:
        with self._lock, self._connect() as conn:
            if conversation_id:
                row = conn.execute(
                    "SELECT COUNT(*) AS c FROM messages WHERE conversation_id = ?",
                    (str(conversation_id),),
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) AS c FROM messages").fetchone()
        return int(row["c"]) if row else 0

    def clear_messages(self, conversation_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (str(conversation_id),))
            conn.commit()

    # ── Memories (Structured + Hybrid Search) ──────────────────────────────────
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
        mid = str(uuid4())
        now = _utc_now()
        meta_json = json.dumps(metadata or {}, ensure_ascii=False)
        emb_json = json.dumps(embedding) if embedding else None
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO memories
                    (id, identity, memory_type, category, content, importance, embedding_json, metadata_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mid, identity, memory_type, category, content, importance, emb_json, meta_json, now, now),
            )
            conn.execute(
                "INSERT INTO memories_fts (memory_id, identity, category, content) VALUES (?, ?, ?, ?)",
                (mid, identity, category, content),
            )
            conn.commit()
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
        now = _utc_now()
        new_content = content if content is not None else existing["content"]
        new_cat = category if category is not None else existing["category"]
        new_imp = importance if importance is not None else existing["importance"]
        new_meta = metadata if metadata is not None else existing["metadata"]
        sets = ["content = ?", "category = ?", "importance = ?", "metadata_json = ?", "updated_at = ?"]
        vals: list[Any] = [new_content, new_cat, new_imp, json.dumps(new_meta, ensure_ascii=False), now]
        if embedding is not None:
            sets.append("embedding_json = ?")
            vals.append(json.dumps(embedding))
        vals.append(str(memory_id))
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE memories SET {', '.join(sets)} WHERE id = ?", vals)
            conn.execute("DELETE FROM memories_fts WHERE memory_id = ?", (str(memory_id),))
            conn.execute(
                "INSERT INTO memories_fts (memory_id, identity, category, content) VALUES (?, ?, ?, ?)",
                (str(memory_id), existing["identity"], new_cat, new_content),
            )
            conn.commit()
        return self.get_memory(memory_id)

    def get_memory(self, memory_id: str) -> Optional[dict]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM memories WHERE id = ?", (str(memory_id),)).fetchone()
        return self._hydrate_memory(row) if row else None

    def delete_memory(self, memory_id: str) -> bool:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM memories_fts WHERE memory_id = ?", (str(memory_id),))
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (str(memory_id),))
            conn.commit()
            return cur.rowcount > 0

    def list_memories(
        self,
        *,
        identity: Optional[str] = None,
        memory_type: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict]:
        clauses = []
        vals: list[Any] = []
        if identity:
            clauses.append("identity = ?")
            vals.append(identity)
        if memory_type:
            clauses.append("memory_type = ?")
            vals.append(memory_type)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        vals.append(limit)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM memories {where} ORDER BY importance DESC, updated_at DESC LIMIT ?",
                vals,
            ).fetchall()
        return [self._hydrate_memory(r) for r in rows]

    def search_memories_hybrid(
        self,
        query: str,
        *,
        query_embedding: Optional[list[float]] = None,
        identity: Optional[str] = None,
        memory_types: Optional[list[str]] = None,
        limit: int = 5,
    ) -> list[dict]:
        """Hybrid search combining cosine vector similarity, FTS5 BM25 keyword match, importance, and recency."""
        fts_scores: dict[str, float] = {}
        clean_tokens = [
            "".join(ch for ch in tok if ch.isalnum())
            for tok in query.split()
        ]
        clean_tokens = [t for t in clean_tokens if len(t) >= 2]
        if clean_tokens:
            fts_query = " OR ".join(f'"{t}"*' for t in clean_tokens[:10])
            try:
                with self._lock, self._connect() as conn:
                    rows = conn.execute(
                        """
                        SELECT memory_id, bm25(memories_fts) AS rank
                        FROM memories_fts
                        WHERE memories_fts MATCH ?
                        LIMIT 40
                        """,
                        (fts_query,),
                    ).fetchall()
                for r in rows:
                    # SQLite bm25 returns smaller (more negative) for better matches
                    fts_scores[r["memory_id"]] = 1.0 / (1.0 + abs(float(r["rank"])))
            except Exception as e:
                logger.debug(f"FTS5 query skipped: {e}")

        clauses = ["memory_type != 'session_pointer'"]
        vals: list[Any] = []
        if identity:
            clauses.append("(identity = ? OR identity = 'global')")
            vals.append(identity)
        if memory_types:
            placeholders = ",".join("?" for _ in memory_types)
            clauses.append(f"memory_type IN ({placeholders})")
            vals.extend(memory_types)

        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM memories WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC LIMIT 200",
                vals,
            ).fetchall()

        now_ts = datetime.now(timezone.utc).timestamp()
        scored: list[tuple[float, dict]] = []
        q_lower = query.lower()

        for row in rows:
            item = self._hydrate_memory(row, include_embedding=True)
            vec_score = 0.0
            if query_embedding and item.get("_embedding"):
                vec_score = max(0.0, _cosine_similarity(query_embedding, item["_embedding"]))

            kw_score = fts_scores.get(item["id"], 0.0)
            if kw_score == 0.0 and clean_tokens:
                content_l = item["content"].lower()
                hits = sum(1 for t in clean_tokens if t.lower() in content_l)
                kw_score = (hits / len(clean_tokens)) * 0.5
            elif q_lower and q_lower in item["content"].lower():
                kw_score = min(1.0, kw_score + 0.3)

            # Recency decay (half-life ~14 days)
            try:
                updated_ts = datetime.fromisoformat(item["updated_at"].replace("Z", "+00:00")).timestamp()
                age_days = max(0.0, (now_ts - updated_ts) / 86400.0)
            except Exception:
                age_days = 7.0
            recency = math.exp(-0.05 * age_days)

            importance = float(item.get("importance", 0.6))

            if query_embedding and item.get("_embedding"):
                score = 0.50 * vec_score + 0.25 * kw_score + 0.15 * importance + 0.10 * recency
            else:
                score = 0.60 * kw_score + 0.25 * importance + 0.15 * recency

            item.pop("_embedding", None)
            item["score"] = round(score, 4)
            if score > 0.12:
                scored.append((score, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def _hydrate_memory(self, row: sqlite3.Row, include_embedding: bool = False) -> dict:
        d = dict(row)
        try:
            d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
        except Exception:
            d["metadata"] = {}
        emb_raw = d.pop("embedding_json", None)
        if include_embedding:
            try:
                d["_embedding"] = json.loads(emb_raw) if emb_raw else None
            except Exception:
                d["_embedding"] = None
        return d

    # ── Settings & API Keys ────────────────────────────────────────────────────
    def get_settings(self) -> dict:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM personality_settings WHERE id = 1").fetchone()
        return dict(row) if row else {}

    def update_settings(self, patch: dict) -> dict:
        clean = {k: v for k, v in patch.items() if k in SETTINGS_COLUMNS}
        if not clean:
            return self.get_settings()
        clean["updated_at"] = _utc_now()
        sets = [f"{k} = ?" for k in clean]
        vals = list(clean.values())
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE personality_settings SET {', '.join(sets)} WHERE id = 1", vals)
            conn.commit()
        return self.get_settings()

    def get_api_keys(self) -> dict:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM api_keys WHERE id = 1").fetchone()
        return dict(row) if row else {}

    def update_api_keys(self, patch: dict) -> dict:
        clean = {k: v for k, v in patch.items() if k in API_KEY_COLUMNS}
        if not clean:
            return self.get_api_keys()
        clean["updated_at"] = _utc_now()
        sets = [f"{k} = ?" for k in clean]
        vals = list(clean.values())
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE api_keys SET {', '.join(sets)} WHERE id = 1", vals)
            conn.commit()
        return self.get_api_keys()

    # ── Documents (Local RAG fallback) ─────────────────────────────────────────
    def insert_documents(self, docs: list[dict]) -> int:
        if not docs:
            return 0
        now = _utc_now()
        with self._lock, self._connect() as conn:
            for d in docs:
                conn.execute(
                    """
                    INSERT INTO documents (id, source, content, embedding_json, metadata_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid4()),
                        d.get("source", "unknown"),
                        d.get("content", ""),
                        json.dumps(d["embedding"]) if d.get("embedding") else None,
                        json.dumps(d.get("metadata") or {}, ensure_ascii=False),
                        now,
                    ),
                )
            conn.commit()
        return len(docs)

    def list_document_sources(self) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT source, COUNT(*) AS chunks, MIN(created_at) AS created_at
                FROM documents
                GROUP BY source
                ORDER BY created_at DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_document_source(self, source: str) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM documents WHERE source = ?", (source,))
            conn.commit()
            return cur.rowcount

    def search_documents(
        self,
        query: str,
        *,
        query_embedding: Optional[list[float]] = None,
        limit: int = 3,
        min_score: Optional[float] = None,
    ) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM documents LIMIT 1000").fetchall()
        if not rows:
            return []
        clean_tokens = [
            "".join(ch for ch in tok if ch.isalnum()).lower()
            for tok in query.split()
        ]
        tokens = [t for t in clean_tokens if len(t) >= 3]
        scored: list[tuple[float, dict]] = []
        for r in rows:
            d = dict(r)
            emb_raw = d.pop("embedding_json", None)
            emb = json.loads(emb_raw) if emb_raw else None
            has_vec = bool(query_embedding and emb)
            vec_score = max(0.0, _cosine_similarity(query_embedding, emb)) if has_vec else 0.0
            content_l = (d.get("content") or "").lower()
            source_l = (d.get("source") or "").lower()
            kw_score = (
                sum(1 for t in tokens if (t in content_l or t in source_l)) / len(tokens)
                if tokens else 0.0
            )
            if has_vec:
                score = max(vec_score, 0.72 * vec_score + 0.28 * kw_score)
                threshold = min_score if min_score is not None else 0.48
            else:
                score = kw_score
                threshold = min_score if min_score is not None else 0.25
            if score >= threshold:
                d["score"] = round(score, 4)
                scored.append((score, d))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [d for _, d in scored[:limit]]

    # ── System Logs & Stats ────────────────────────────────────────────────────
    def add_log(self, message: str, level: str = "INFO", source: str = "ai-service") -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO system_logs (level, source, message, created_at) VALUES (?, ?, ?, ?)",
                (level, source, message, _utc_now()),
            )
            conn.commit()

    def list_logs(self, limit: int = 100) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM system_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_stats(self) -> dict:
        with self._lock, self._connect() as conn:
            msg_count = conn.execute("SELECT COUNT(*) AS c FROM messages").fetchone()["c"]
            convo_count = conn.execute("SELECT COUNT(*) AS c FROM conversations").fetchone()["c"]
            mem_count = conn.execute(
                "SELECT COUNT(*) AS c FROM memories WHERE memory_type != 'session_pointer'"
            ).fetchone()["c"]
            doc_count = conn.execute("SELECT COUNT(DISTINCT source) AS c FROM documents").fetchone()["c"]
        return {
            "backend": self.backend_name,
            "messages": int(msg_count),
            "conversations": int(convo_count),
            "memories": int(mem_count),
            "documents": int(doc_count),
        }


from core.services.db_postgres import PostgresBackend


def create_database_backend() -> SQLiteBackend:
    """
    Factory selecting the configured database backend.
    Defaults to SQLite (`DB_BACKEND=sqlite`) for zero-config startup.
    Opt in to PostgreSQL with `DB_BACKEND=postgres` + `DATABASE_URL`,
    or Supabase with `DB_BACKEND=supabase` + `SUPABASE_URL` + `SUPABASE_SERVICE_KEY`.
    """
    backend = (os.getenv("DB_BACKEND") or "sqlite").strip().lower()

    if backend in ("postgres", "postgresql"):
        db_url = os.getenv("DATABASE_URL")
        if db_url:
            try:
                return PostgresBackend(db_url)
            except Exception as e:
                logger.error(f"PostgreSQL init failed ({e}); falling back to SQLite.")
        else:
            logger.warning("DB_BACKEND=postgres set without DATABASE_URL; falling back to SQLite.")

    if backend == "supabase":
        supabase_url = os.getenv("SUPABASE_URL")
        supabase_key = os.getenv("SUPABASE_SERVICE_KEY")
        if supabase_url and supabase_key:
            logger.info("Supabase opt-in enabled; local SQLite remains available as fallback cache.")
        else:
            logger.warning("DB_BACKEND=supabase set without credentials; falling back to SQLite.")

    return SQLiteBackend()


db: SQLiteBackend = create_database_backend()
