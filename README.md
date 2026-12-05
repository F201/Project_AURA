# AURA — Advanced Universal Responsive Avatar

**AURA** is the local-first AI research assistant and mascot of the **Advanced Software Engineering (ASE) Laboratory**, combining multi-tool academic & web research, semantic document memory (RAG), real-time hands-free voice interaction, and a browser-rendered Live2D avatar.

Only **one API key** (`OPENROUTER_API_KEY`) is required to run the full stack locally — database, embeddings, OCR, web search/scraping, WebRTC signaling, STT, and TTS all run locally out of the box.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | React 19, Vite, TailwindCSS |
| **Avatar** | `pixi-live2d-display` (Cubism 4), `ParameterBus` (`IdleLayer`, `TrackingLayer`, `ExpressionLayer`) |
| **LLM & Parallel Tools** | OpenRouter (`deepseek/deepseek-v4.1-flash-1017` default), OpenAI, Groq, or local Ollama |
| **Research Tools** | Self-hosted **Firecrawl v2** (+ SearXNG + Playwright), **arXiv API**, **Semantic Scholar API** (with optional Firecrawl Cloud opt-in) |
| **Memory & RAG** | FastAPI + **SQLite** (`data/aura.db`), **FastEmbed** (`paraphrase-multilingual-MiniLM-L12-v2`, 384-dim ID/EN), **RapidOCR** (`PDF` / `PPTX` / `PNG` / `JPG` / `MD` / `TXT`) |
| **Voice Pipeline** | Self-hosted **LiveKit** (`ws://localhost:7880`), **faster-whisper** (local CPU int8 STT with live `ID`/`EN`/`Auto` switcher), **Faster-Qwen3-TTS** (local GPU voice clone with CUDA graphs & number normalization) |
| **Lip Sync & Expressions** | Web Audio `AnalyserNode` RMS mouth sync + LLM function tool `set_avatar_expression` with playhead-synced per-sentence sequences |

---

## Key Capabilities

- **Multi-Tool Research Engine**: Runs `search_arxiv_papers`, `search_semantic_scholar`, `web_search`, and `scrape_webpage` in parallel, emitting live tool activity pills and clickable citation cards in chat (and live avatar research animation during voice calls).
- **Zero-Key Local RAG & OCR**: Upload `.pdf`, `.pptx`, `.md`, `.txt`, or image screenshots (`.png`/`.jpg`) via the Knowledge Base page. Scanned documents and images are extracted locally via `rapidocr-onnxruntime`, embedded with `fastembed`, deduplicated on re-upload, and cited inline.
- **Persistent Memory & Post-Call Consolidation**: Conversations, summaries, and structured user facts persist in SQLite (`data/aura.db`) and are inspectable/editable in the Memory Inspector. Voice calls consolidate long-term facts automatically when a call ends.
- **Hands-Free Voice + Playhead-Synced Live2D Expressions**:
  - `set_avatar_expression` supports single expressions and ordered per-sentence `sequence` transitions synced directly to the LiveKit audio playhead (voice-only; disabled in text chat).
  - Live **`ID` | `EN` | `Auto`** STT language switcher right inside the call overlay, with an auto-detect guard preventing non-ID/EN language hallucinations.
  - Real-time status pills for Qwen3-TTS CUDA graph warmup and live web/paper research.
- **Silent Background Launch (Windows PM2)**: `start_aura.bat` launches all 4 services via PM2 (`ai-service`, `dashboard`, `token-server`, `voice-agent`) with zero console popups and no browser auto-open.

---

## Quick Start (Windows)

### 1. Prerequisites

| Tool | Requirement |
|------|-------------|
| **Python** | `3.10` – `3.12` (recommended `3.12`) |
| **Node.js** | LTS (`20+`) + global PM2 (`npm install -g pm2`) |
| **Docker Desktop** | For local LiveKit (`:7880`) and self-hosted Firecrawl v2 (`:3002`) |
| **NVIDIA GPU** | Recommended for local `Faster-Qwen3-TTS` (works cleanly on 6 GB VRAM e.g. RTX 4050; CPU fallback via `TTS_TYPE=edge` or `piper`) |

### 2. Clone & Configure `.env`

```powershell
git clone https://github.com/F201/Project_AURA.git
cd Project_AURA
copy .env.example .env
```

Open `.env` and set your `OPENROUTER_API_KEY`. All local defaults (SQLite, FastEmbed, Firecrawl v2, LiveKit dev server, faster-whisper, Qwen3-TTS) are pre-configured.

### 3. Start Local Infrastructure (Docker)

```powershell
docker compose up -d livekit firecrawl-redis firecrawl-nuq-postgres firecrawl-rabbitmq firecrawl-playwright firecrawl-searxng firecrawl
```

- LiveKit signaling server: `ws://localhost:7880`
- Local Firecrawl v2 API: `http://localhost:3002/v2`

### 4. Install Python & Frontend Dependencies

```powershell
# Python virtualenv (example inside ai-service/venv or shared venv)
python -m venv ai-service\venv
ai-service\venv\Scripts\pip install -r ai-service\requirements.txt -r voice-agent\requirements.txt

# Dashboard dependencies
cd dashboard
npm install
cd ..
```

### 5. Launch AURA Silently via PM2

```powershell
.\start_aura.bat
```

Open **http://localhost:5173** in your browser.

Useful PM2 commands:
```powershell
pm2 status              # Check all 4 services
pm2 logs                # Stream live logs
pm2 restart all         # Restart after config changes
pm2 stop all            # Stop background services
```

---

## Project Structure

```text
Project_AURA/
├── ai-service/             # FastAPI backend (Chat, Voice SSE, Research, RAG, Memory, Settings)
├── core/                   # Shared AuraBrain graph, research/avatar tools, embeddings, OCR, SQLite/PG DB
├── voice-agent/            # LiveKit agent (LocalWhisperSTT, AuraTTS/Qwen3-TTS, AvatarBridge, token server)
├── dashboard/              # React + Vite web dashboard & browser Live2D renderer
├── infra/searxng/          # Local SearXNG config for self-hosted Firecrawl v2
├── scripts/run_hidden.js   # Windows silent child-process wrapper for PM2
├── docs/                   # Installation, configuration, usage, and architecture guides
├── docker-compose.yml      # Local LiveKit + Firecrawl v2 + optional Postgres/full stack
├── ecosystem.config.js     # PM2 multi-service launcher config
└── start_aura.bat          # Windows silent one-click PM2 launcher
```

---

## Documentation

- [Installation Guide](./docs/getting-started/INSTALLATION.md)
- [Configuration Reference](./docs/getting-started/CONFIGURATION.md)
- [Usage & Troubleshooting Guide](./docs/getting-started/USAGE.md)
- [Architecture Overview](./docs/architecture/ARCHITECTURE.md)
- [Contributing](./CONTRIBUTING.md)

## License

MIT — see [LICENSE](./LICENSE).
