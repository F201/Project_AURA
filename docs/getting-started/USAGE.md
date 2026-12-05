# Usage & Troubleshooting Guide

Once Docker services and PM2 are running, open **[http://localhost:5173](http://localhost:5173)**.

---

## 1. Text Chat & Multi-Tool Research

- Ask casual questions or technical Software Engineering / research prompts in **Bahasa Indonesia** or **English**.
- AURA can invoke multiple research tools **in parallel** in a single turn:
  - `search_arxiv_papers` — arXiv preprints, authors, abstracts, and PDF links
  - `search_semantic_scholar` — peer-reviewed papers, citation counts, and DOIs
  - `web_search` / `scrape_webpage` — live web search and full-page markdown extraction via local Firecrawl v2
- Tool activity indicators and clickable source/document citation cards appear directly under each response.
- Note: `set_avatar_expression` is intentionally **disabled in text chat** so normal chat responses stay fast and tool-clean.

---

## 2. Knowledge Base (Local RAG + RapidOCR)

1. Open **Admin → Knowledge Base** in the sidebar.
2. Upload `.pdf`, `.pptx`, `.md`, `.txt`, or image files (`.png`, `.jpg`, `.jpeg`, `.webp`).
3. Scanned PDFs and images are processed locally with **RapidOCR** (`rapidocr-onnxruntime`), chunked, embedded with **FastEmbed** (`paraphrase-multilingual-MiniLM-L12-v2`), and stored in SQLite (`data/aura.db`). Re-uploading the same filename automatically replaces its previous chunks without duplicating entries.
4. Ask about uploaded files in either **Text Chat** or a **Voice Call** — matching passages are injected automatically and cited as `Document` cards.

---

## 3. Memory Inspector

- Open **Admin → Memory Inspector** to view, add, or delete structured long-term user facts stored in SQLite.
- Memory consolidation for voice calls runs automatically **when you hang up** (never mid-turn), keeping voice latency low.

---

## 4. Hands-Free Voice Calls & Live2D Avatar

1. Click the **Call** button in the chat header to open the full-screen white `CallOverlay` with the centered Live2D avatar.
2. **Warmup Status Pill**: On the first call right after starting `voice-agent`, a pill displays live progress (`Loading Qwen3-TTS & capturing CUDA graphs...`) until ready.
3. **Live STT Language Switcher (`ID` | `EN` | `Auto`)**:
   - Located in the top-right corner of the call overlay and saved in `localStorage`.
   - **`ID`** (default): Locks Whisper to Indonesian (+ English technical terms).
   - **`EN`**: Locks Whisper to English.
   - **`Auto`**: Auto-detects Indonesian/English only — rejects unrelated languages (Japanese, Korean, Chinese, etc.) and falls back to `id`.
4. **Playhead-Synced Per-Sentence Expressions**:
   - In voice calls, AURA invokes `set_avatar_expression` (single mood or ordered per-sentence `sequence`) on every turn.
   - Each emotion beat is queued FIFO and scheduled against the LiveKit audio playhead so expressions transition cleanly sentence-by-sentence as she speaks.
5. **Research Feedback During Calls**:
   - When AURA searches arXiv / Semantic Scholar / Firecrawl during a voice call, a floating research pill (`Searching arXiv: ...` / `Searching web: ...`) appears and the Live2D avatar enters its scanning/reading `SEARCHING` animation until she starts speaking the answer.

---

## Troubleshooting

### Call fails with `ERR_CONNECTION_REFUSED` on `ws://localhost:7880`
- Docker Desktop is not running or the `livekit` container is stopped. Start it with:
  ```powershell
  docker compose up -d livekit
  ```

### Web search / scraping returns connection error on `localhost:3002`
- Start the self-hosted Firecrawl v2 stack in Docker:
  ```powershell
  docker compose up -d firecrawl-redis firecrawl-nuq-postgres firecrawl-rabbitmq firecrawl-playwright firecrawl-searxng firecrawl
  ```
- Or opt into Firecrawl Cloud by clearing `FIRECRAWL_BASE_URL` and setting `FIRECRAWL_API_KEY` in `.env`, then running `pm2 restart ai-service --update-env`.

### Slow or glitchy TTS on a 6 GB GPU
- Ensure `.env` keeps Whisper on CPU (`STT_DEVICE=cpu`, `STT_COMPUTE_TYPE=int8`, `STT_MODEL=base`) and `QWEN_TTS_MAX_SEQ_LEN=256`, then run `pm2 restart voice-agent --update-env`.
- If running without an NVIDIA GPU, set `TTS_TYPE=edge` (or `TTS_TYPE=piper`) in `.env` and restart `voice-agent`.

### Checking logs
```powershell
pm2 status
pm2 logs ai-service --lines 50
pm2 logs voice-agent --lines 50
```
