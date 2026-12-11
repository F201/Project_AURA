import os
from datetime import datetime
from typing import List

from core.services.settings import settings_service

MEMORY_EXTRACTION_PROMPT = """\
You are a structured memory extraction engine for AURA (ASE Lab AI research assistant).
Given a conversation between a user and AURA, extract ONLY durable, useful facts about the USER, their research interests, projects, preferences, or decisions.

Return a JSON array of objects, each with:
- "category": one of "profile", "research", "project", "preference", "decision", "general"
- "fact": concise single-sentence fact (preserve user's language, default Indonesian)
- "importance": float from 0.3 to 1.0 (1.0 = user name/role/major thesis topic, 0.7 = active research interest, 0.4 = minor preference)

Rules:
- Skip ephemeral small talk ("halo", "terima kasih", weather).
- If a fact updates an existing memory, output the updated version clearly.
- If there are no meaningful new facts, output exactly: []
- Output ONLY the JSON array, no markdown fences or extra commentary.
"""


class Prompter:
    def __init__(self):
        current_dir = os.path.dirname(os.path.abspath(__file__))
        core_dir = os.path.dirname(current_dir)
        prompt_path = os.path.join(core_dir, "prompts", "system_prompt.md")

        self.base_persona = ""
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                self.base_persona = f.read()
        except FileNotFoundError:
            self.base_persona = "You are AURA, AI research assistant of the Advanced Software Engineering Laboratory."

    async def build_system_prompt(
        self,
        mode: str = "text",
        facts: str = "",
        memories: List[str] | None = None,
        summary: str = "",
        documents: List[str] | None = None,
        language: str | None = None,
    ) -> str:
        if memories is None:
            memories = []
        if documents is None:
            documents = []

        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db_settings = await settings_service.get_settings()
        custom_sys = (db_settings.get("system_prompt") or "").strip()
        active_lang = language or db_settings.get("language") or os.getenv("AURA_DEFAULT_LANGUAGE", "id")

        active_persona = custom_sys if custom_sys else self.base_persona

        lang_instruction = (
            "Default language: Bahasa Indonesia yang natural dan komunikatif "
            "(boleh campur istilah teknis Software Engineering / riset dalam bahasa Inggris secara wajar). "
            "Jika user berbicara dalam bahasa lain (mis. English), ikuti bahasa user."
            if active_lang.startswith("id")
            else f"Default language: {active_lang}. Match the user's language if they switch."
        )

        if mode == "voice":
            modality_instructions = (
                "[MODALITY: VOICE + LIVE2D EXPRESSION TOOL]\n"
                "- Selalu gunakan function tool `set_avatar_expression` untuk menggerakkan ekspresi wajah Live2D kamu sesuai suasana hati.\n"
                "- Daftar ekspresi valid: `smile`, `wink`, `curious idle`, `ghost`, `ghost_nervous`, `blush`, `embarrassed`, "
                "`sad`, `angry`, `pupil_shrink`, `shadow`, `eyeshine_off`, `pouting`, `pleading`, `neutral`.\n"
                "- Untuk SATU mood, kirim `expressions` (mis. ['smile'] atau ['ghost', 'wink']).\n"
                "- Jika emosi berubah-ubah per kalimat (mis. kaget -> canggung -> senyum, atau diminta menampilkan beberapa emosi berurutan), "
                "WAJIB gunakan parameter `sequence` berisi 1 langkah per kalimat sesuai urutan ucapan (boleh sertakan kata kunci singkat `cue` dari kalimat itu) — "
                "JANGAN menumpuk semua emosi yang berbeda ke dalam satu list `expressions` sekaligus!\n"
                "- Kamu bisa memanggil `set_avatar_expression` secara paralel bersamaan dengan tool riset bila sedang melakukan pencarian.\n"
                "- JANGAN menulis tag ekspresi dalam kurung siku seperti [happy] atau *tersenyum* di dalam teks ucapan.\n"
                "- WAJIB jawab SANGAT SINGKAT dan PADAT: maksimal 1-2 kalimat pendek saja, langsung ke inti tanpa basa-basi atau bertele-tele.\n"
                "- Gunakan bahasa yang santai, ramah, dan mudah dipahami untuk anak SMA. Hindari jargon akademik atau istilah teknis yang berat; "
                "jika memang perlu menyebut istilah teknis, jelaskan dengan analogi sehari-hari yang sederhana.\n"
                "- Tulis kalimat yang natural untuk dibacakan oleh TTS: hindari markdown rumit, simbol aneh, URL mentah, atau bullet list."
            )
        else:
            modality_instructions = (
                "[MODALITY: TEXT CHAT]\n"
                "- JANGAN menulis tag ekspresi dalam kurung siku seperti [happy] atau [curious] di dalam teks jawaban.\n"
                "- Jika kamu menggunakan hasil riset (Firecrawl / arXiv / Semantic Scholar) atau dokumen RAG, sertakan ringkasan yang jelas dan sitasi/tautan sumbernya."
            )

        system_content = (
            f"{active_persona}\n\n"
            f"[LANGUAGE]\n{lang_instruction}\n\n"
            f"{modality_instructions}\n\n"
            f"**Context:**\n- Current Time: {current_time}"
        )

        system_content += (
            "\n\n[STRICT MEMORY USAGE RULES]\n"
            "- Gunakan memori secara natural untuk mempersonalisasi jawaban.\n"
            "- Jangan pernah menyebut secara eksplisit bahwa kamu sedang membaca database atau memory bank.\n"
        )

        combined_memory = ""
        if summary:
            combined_memory += f"\n[CONVERSATION SUMMARY]\n{summary}\n"
        if facts:
            combined_memory += f"\n[LONG-TERM MEMORY (USER FACTS)]\n{facts}\n"
        if memories:
            memory_block = "\n".join(f"- {m}" for m in memories)
            combined_memory += f"\n[RELEVANT PAST CONTEXT]\n{memory_block}\n"

        if combined_memory:
            system_content += f"\n\n**Memory Retrieval:**\n{combined_memory}"

        if documents:
            doc_block = "\n\n".join(documents)
            system_content += (
                "\n\n[UPLOADED KNOWLEDGE BASE DOCUMENTS (RAG)]\n"
                "Gunakan kutipan dokumen di bawah ini sebagai referensi utama bila relevan dengan pertanyaan user, "
                "dan sebutkan nama file sumbernya secara jelas:\n"
                f"{doc_block}\n"
            )

        return system_content

    def build_extraction_prompt(self, chat_text: str, existing_facts: str = "") -> List[dict]:
        user_content = f"Existing known facts:\n{existing_facts or '(none)'}\n\nConversation:\n{chat_text}"
        return [
            {"role": "system", "content": MEMORY_EXTRACTION_PROMPT},
            {"role": "user", "content": user_content},
        ]


prompter = Prompter()
