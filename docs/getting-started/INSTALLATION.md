# Installation Guide

Project AURA runs locally with **zero cloud accounts** beyond a single LLM API key (`OPENROUTER_API_KEY`, or local Ollama). Local infrastructure (LiveKit + self-hosted Firecrawl v2) runs in Docker, while the Python AI/Voice services and React dashboard run natively via PM2 for full GPU acceleration and fast iteration.

---

## System Requirements

- **OS**: Windows 10/11 (primary), macOS, or Linux
- **Python**: `3.10` – `3.12` (recommended `3.12`; `3.13+` is not yet supported by all voice dependencies)
- **Node.js**: LTS (`20+`) + PM2 (`npm install -g pm2`)
- **Docker Desktop**: Runs local LiveKit (`:7880`) and self-hosted Firecrawl v2 (`:3002`)
- **NVIDIA GPU** (recommended): Runs local `Faster-Qwen3-TTS` voice cloning with CUDA graphs (tuned for 6 GB+ VRAM such as RTX 4050; CPU fallback available via `TTS_TYPE=edge` or `piper`)
- **Microphone & Speakers**: For hands-free voice calls

---

## 1. Clone & Configure `.env`

```powershell
git clone https://github.com/F201/Project_AURA.git
cd Project_AURA
copy .env.example .env
```

Edit `.env` and fill in `OPENROUTER_API_KEY` (get one at [openrouter.ai/keys](https://openrouter.ai/keys)).
See [Configuration Reference](CONFIGURATION.md) for optional cloud providers, GPU/CPU tuning, and database backends.

---

## 2. Start Local Docker Services (LiveKit + Firecrawl v2)

Make sure **Docker Desktop** is running, then start the local voice signaling server and self-hosted Firecrawl v2 stack:

```powershell
docker compose up -d livekit firecrawl-redis firecrawl-nuq-postgres firecrawl-rabbitmq firecrawl-playwright firecrawl-searxng firecrawl
```

Verify containers are healthy:

```powershell
docker compose ps
```

- **LiveKit** should listen on `ws://localhost:7880` (`devkey` / `secret`).
- **Firecrawl v2** should listen on `http://localhost:3002/v2` (backed by local SearXNG in `infra/searxng/settings.yml` and headless Playwright — no Firecrawl Cloud API key needed).

> **Note**: If you don't want to run local Firecrawl in Docker, you can opt into Firecrawl Cloud by setting `FIRECRAWL_BASE_URL=` (empty) and `FIRECRAWL_API_KEY=fc-...` in `.env` (or skip web scraping and rely on arXiv + Semantic Scholar, which work without Docker or keys).

---

## 3. Install Python Dependencies

Create a Python 3.12 virtual environment and install both `ai-service` and `voice-agent` requirements:

```powershell
python -m venv ai-service\venv
ai-service\venv\Scripts\pip install --upgrade pip
ai-service\venv\Scripts\pip install -r ai-service\requirements.txt -r voice-agent\requirements.txt
```

If using an NVIDIA GPU for `Faster-Qwen3-TTS`, ensure CUDA-enabled PyTorch is installed in that virtualenv (e.g., `pip install torch --index-url https://download.pytorch.org/whl/cu124`).

> **Shared Virtualenv**: `ecosystem.config.js` automatically resolves Python in this order:
> 1. `ai-service/venv/Scripts/python.exe` (and `voice-agent/venv/Scripts/python.exe` for the voice services)
> 2. `../backend/.venv/Scripts/python.exe` (monorepo shared venv fallback)
> 3. System `python`

---

## 4. Install Dashboard Dependencies

```powershell
cd dashboard
npm install
cd ..
```

---

## 5. Launch AURA Silently via PM2

Install PM2 once if you haven't already:

```powershell
npm install -g pm2
```

Then start all services silently in the background (no console popups, no browser auto-open):

```powershell
.\start_aura.bat
```

This starts up to 4 managed PM2 processes defined in `ecosystem.config.js`:

| PM2 App | Port | Purpose |
|---------|------|---------|
| `ai-service` | `8001` | FastAPI backend (Chat, Voice SSE, Research tools, RAG, Memory, Settings) |
| `dashboard` | `5173` | React + Vite web dashboard & Live2D renderer |
| `token-server` | `8082` | LiveKit JWT token minting for browser calls *(auto-enabled when `LIVEKIT_URL` is set)* |
| `voice-agent` | — | LiveKit Python agent (`LocalWhisperSTT` + `AuraTTS` + `AvatarBridge`) *(auto-enabled when `LIVEKIT_URL` is set)* |

First run downloads the local models automatically:
- **FastEmbed**: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (~220 MB, 384-dim Indonesian + English)
- **faster-whisper**: `base` (~150 MB)
- **Qwen3-TTS**: `Qwen/Qwen3-TTS-12Hz-0.6B-Base` (~1.2 GB, plus one-time CUDA graph warmup on startup)

Open **[http://localhost:5173](http://localhost:5173)** in your browser.

---

## 6. Running Tests

```powershell
# Backend unit tests (22 tests)
cd ai-service
.\venv\Scripts\python -m pytest tests/unit -v

# Voice agent unit tests (30 tests)
cd ..\voice-agent
..\ai-service\venv\Scripts\python -m pytest tests/test_avatar_bridge.py tests/test_emotion_parsing.py tests/test_tts_numbers.py -v

# Frontend unit tests (33 tests) & production build
cd ..\dashboard
npx vitest run
npm run build
```
