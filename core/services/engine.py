import asyncio
import json
import logging
import re
from uuid import UUID

from core.services.llm import llm_service
from core.services.memory import memory_service
from core.services.prompter import prompter

logger = logging.getLogger(__name__)


def _parse_extracted_facts(raw_text: str) -> list[dict]:
    """Parse structured JSON facts from LLM output, falling back gracefully to bullet lines."""
    if not raw_text or "NO_FACTS" in raw_text:
        return []

    # Try extracting a JSON array block
    match = re.search(r"\[[\s\S]*\]", raw_text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                parsed = []
                for item in data:
                    if isinstance(item, dict) and item.get("fact"):
                        parsed.append(
                            {
                                "fact": str(item["fact"]).strip(),
                                "category": str(item.get("category", "general")).strip().lower(),
                                "importance": max(0.1, min(1.0, float(item.get("importance", 0.7)))),
                            }
                        )
                    elif isinstance(item, str) and item.strip():
                        parsed.append({"fact": item.strip(), "category": "general", "importance": 0.6})
                if parsed:
                    return parsed
        except Exception:
            pass

    # Fallback: line-by-line extraction
    facts = []
    for line in raw_text.splitlines():
        clean = line.strip().lstrip("-•* ").strip()
        if clean and len(clean) >= 6 and "NO_FACTS" not in clean:
            facts.append({"fact": clean, "category": "general", "importance": 0.6})
    return facts


class MemoryEngine:
    """
    Background memory consolidation engine:
    1. Extracts structured, categorized facts about the user & their research.
    2. Deduplicates / updates existing facts in long-term memory.
    3. Maintains a rolling conversation summary for long research sessions.
    """

    async def extract_and_save_facts(
        self, conversation_id: UUID | str, identity: str = "anonymous"
    ) -> list[dict]:
        if not conversation_id:
            return []

        try:
            history = await memory_service.get_history(conversation_id, n=20)
            if not history:
                return []

            chat_text = "\n".join(
                f"{'User' if m['role'] == 'user' else 'AURA'}: {m['content']}"
                for m in history
            )

            existing_facts = await memory_service.get_long_term_memories(identity, limit=15)
            messages = prompter.build_extraction_prompt(chat_text, existing_facts=existing_facts)

            response = await asyncio.to_thread(llm_service.generate, messages)
            raw = response.get("raw") or response.get("text", "")
            facts = _parse_extracted_facts(raw)

            saved = []
            for item in facts:
                row = await memory_service.upsert_fact(
                    identity=identity,
                    fact=item["fact"],
                    category=item["category"],
                    importance=item["importance"],
                    conversation_id=str(conversation_id),
                )
                saved.append(row)

            # Update rolling summary when conversation has enough turns
            if len(history) >= 8:
                await self.update_rolling_summary(conversation_id, history)

            logger.info(
                f"MemoryEngine: Consolidated {len(saved)} structured facts for '{identity}' (conv={conversation_id})"
            )
            return saved

        except Exception as e:
            logger.error(f"MemoryEngine error during extraction: {e}", exc_info=True)
            return []

    async def update_rolling_summary(
        self, conversation_id: UUID | str, history: list[dict]
    ) -> str:
        try:
            prev_summary = await memory_service.get_conversation_summary(conversation_id)
            chat_text = "\n".join(
                f"{'User' if m['role'] == 'user' else 'AURA'}: {m['content']}"
                for m in history[-12:]
            )
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "Summarize this conversation concisely in 2-4 bullet points (in the user's language, "
                        "default Indonesian). Focus on research topics, key findings, papers discussed, "
                        "and open questions. Output plain text only without emotion tags."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Previous summary:\n{prev_summary or '(none)'}\n\n"
                        f"Recent messages:\n{chat_text}"
                    ),
                },
            ]
            response = await asyncio.to_thread(llm_service.generate, prompt)
            summary = (response.get("text") or "").strip()
            if summary:
                await memory_service.update_conversation(conversation_id, summary=summary)
            return summary
        except Exception as e:
            logger.warning(f"MemoryEngine.update_rolling_summary skipped: {e}")
            return ""


memory_engine = MemoryEngine()
