# Configuration Reference

Copy `.env.example` to `.env` in the repository root. AURA loads `.env` from the repository root automatically across `ai-service`, `core`, `voice-agent`, and `ecosystem.config.js`.

Only **`OPENROUTER_API_KEY`** is required for a full local setup.

---

## 1. LLM Providers

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENROUTER_API_KEY` | *(required)* | OpenRouter API key ([openrouter.ai/keys](https://openrouter.ai/keys)). Can also be updated from the Dashboard **API Keys** page. |
| `DEFAULT_LLM_MODEL` | `deepseek/deepseek-v4.1-flash-1017` | Default model ID routed through OpenRouter. |
| `AURA_DEFAULT_LANGUAGE` | `id` | Default reply language (`id` for Bahasa Indonesia, `en` for English). |
| `OPENAI_API_KEY` | *(optional)* | Used when switching provider to `openai` in Personality Settings. |
| `GROQ_API_KEY` | *(optional)* | Used when switching provider to `groq` in Personality Settings. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama endpoint when provider is set to `ollama`. |

---

## 2. Database, Memory & Local RAG

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_BACKEND` | `sqlite` | `sqlite` (zero-config default, stored in `data/aura.db`), `postgres`, or `supabase`. |
| `SQLITE_DB_PATH` | *(auto: `<repo>/data/aura.db`)* | Optional override path for SQLite storage. |
| `DATABASE_URL` | *(optional)* | PostgreSQL connection string when `DB_BACKEND=postgres`. |
| `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` | *(optional)* | Supabase credentials when `DB_BACKEND=supabase`. |
| `EMBEDDING_PROVIDER` | `local` | Uses local `fastembed` with zero API keys. |
| `LOCAL_EMBEDDING_MODEL` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | 384-dim multilingual (Indonesian + English) embedding model for RAG & hybrid memory search. |

---

## 3. Research Tools (Firecrawl v2, arXiv, Semantic Scholar)

| Variable | Default | Description |
|----------|---------|-------------|
| `FIRECRAWL_BASE_URL` | `http://localhost:3002/v2` | Local self-hosted Firecrawl v2 endpoint (via `docker compose`). Leave empty to opt into Firecrawl Cloud. |
| `FIRECRAWL_API_KEY` | *(optional)* | Only needed if opting into Firecrawl Cloud (`https://api.firecrawl.dev/v2`) or as a cloud fallback. |
| `SEMANTIC_SCHOLAR_API_KEY` | *(optional)* | Both arXiv and Semantic Scholar work without a key; setting a key increases Semantic Scholar rate limits. |

> **SearXNG Note**: `infra/searxng/settings.yml` disables DuckDuckGo (which is blocked in some regions including Indonesia) and enables Google, Bing, Brave, Qwant, Wikipedia, and arXiv for reliable local `web_search`.

---

## 4. Voice Pipeline (Local LiveKit, STT & TTS)

### Local LiveKit Server
| Variable | Default | Description |
|----------|---------|-------------|
| `LIVEKIT_URL` | `ws://localhost:7880` | Local LiveKit Docker container (`--dev` mode) or LiveKit Cloud `wss://...`. |
| `LIVEKIT_API_KEY` | `devkey` | Local dev key (or LiveKit Cloud key). |
| `LIVEKIT_API_SECRET` | `secret` | Local dev secret (or LiveKit Cloud secret). |

### Speech-to-Text (STT)
| Variable | Default | Description |
|----------|---------|-------------|
| `STT_TYPE` | `whisper` | `whisper` (local `faster-whisper`, default) or `deepgram` (cloud opt-in via `DEEPGRAM_API_KEY`). |
| `STT_LANGUAGE` | `id` | Default STT language (`id`, `en`, or `auto`). Can be switched live mid-call from the top-right pill in `CallOverlay`. In `auto` mode, detection is restricted to `id`/`en`/`ms` to prevent foreign-language hallucinations. |
| `STT_MODEL` | `base` | Whisper model size (`base` is fast and accurate on CPU `int8`; `small` can be used on higher-core CPUs). |
| `STT_DEVICE` | `cpu` | Keep on `cpu` on 6 GB GPUs so Qwen3-TTS owns 100% of VRAM without Windows WDDM paging. |
| `STT_COMPUTE_TYPE` | `int8` | Quantization for CPU inference (`int8`). |

### Text-to-Speech (TTS)
| Variable | Default | Description |
|----------|---------|-------------|
| `TTS_TYPE` | `qwen` | `qwen` (local GPU `Faster-Qwen3-TTS` Hu Tao voice clone), `edge` (free cloud neural Indonesian), `piper` (offline CPU Indonesian), `cartesia`, or `openai`. |
| `TTS_LANGUAGE` | `id` | Primary spoken language. |
| `QWEN_TTS_LANGUAGE` | `Auto` | Qwen3-TTS synthesis mode (numbers, years, and percentages are normalized to Indonesian/English words automatically before synthesis). |
| `QWEN_TTS_MAX_SEQ_LEN` | `256` | Context length for CUDA graph capture — `256` fits comfortably in 6 GB VRAM (e.g., RTX 4050) alongside Windows desktop apps. |
| `EDGE_TTS_VOICE` | `id-ID-GadisNeural` | Voice used when `TTS_TYPE=edge`. |
| `PIPER_VOICE` | `id_ID-news_tts-medium` | Voice used when `TTS_TYPE=piper`. |

---

## 5. Optional / Internal Settings

| Variable | Default | Description |
|----------|---------|-------------|
| `INTERNAL_API_KEY` | `aura-internal-secret` | Shared auth token between `voice-agent` and `ai-service` (`/api/v1/chat/voice` and `/api/v1/memory/extract`). |
| `VTUBE_ENABLED` | `false` | Set to `true` only if driving a standalone VTube Studio window in addition to the built-in browser Live2D avatar. |
