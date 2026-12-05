# Project AURA — Agent Engineering Rules

Follow these rules strictly on every task in this repository.

## 1. Never Claim E2E Verification Without Testing the Real Path
- Do **not** call something "E2E verified" after running only synthetic unit/TestClient shortcuts.
- **Audio / Voice**: Test with a real audio file upload/recording through the actual STT → LLM → TTS path, never only a `text=` bypass.
- **Frontend / UI**: Visually inspect the rendered app in a real browser (or screenshot) after UI edits. Never ship unverified icon names, layout changes, or canvas/avatar changes.
- **Process Managers (PM2 / Docker / scripts)**: Actually run the exact launcher/config and confirm every defined service stays `online` with `0` crash loops and clean logs.
- **One pillar at a time**: Finish and verify one feature end-to-end before moving to the next. Do not pile unverified changes across dozens of files.

## 2. Respect Scope & Do Not Redesign Existing UI Unasked
- When the user says "don't change much of the UI" or "don't rebuild the UI", preserve the existing layout, theme, props, and component structure.
- **Never** rewrite working screens (like `CallOverlay.jsx`) into a different visual theme or drop required props (e.g. `AvatarRenderer` requires `width` and `height` because its PixiJS canvas is a module-scoped singleton).
- **Icon font safety**: This project loads `Material Icons Round` (`material-icons-round`), **not** `Material Symbols`. Never use Material Symbols names (`dock_to_right`, `dock_to_left`, `edit_square`, etc.) — they render as broken text/boxes. Use verified `Material Icons Round` names or inline SVGs.

## 3. No Buzzword / AI-Slop Copy
- Use plain, direct, representative UI labels (e.g. `Database`, `Chat Messages`, `Saved Memories`).
- Never invent sci-fi/AI filler labels like `Neural Synapse`, `Cognitive Core`, or marketing taglines on internal cards.

## 4. Backend, Streaming & Memory Discipline
- **Never use CWD-relative filesystem paths** (`Path("data/...")`). Always anchor paths to `PROJECT_ROOT = Path(__file__).resolve().parents[...]` so services start cleanly from any working directory.
- **Streaming must actually stream**: Never buffer an entire multi-step agent turn behind `ainvoke` and dump one payload at the end when `stream=True`. Stream live tool status and tokens incrementally.
- **Tool-calling loops**: Never swing between overly tight caps and uncapped infinite loops. Test actual model behavior (e.g. DeepSeek tool calls + DSML output) and keep a sensible, tested bound with duplicate-query deduplication.
- **Memory extraction**: Do **not** run LLM fact-extraction on every single chat turn. Persist conversation messages immediately (so refreshes never lose chat), and consolidate long-term facts only when a session ends or is explicitly requested.
- **Keep dependencies minimal and compatible** with the repo's actual Python environment (check installed library versions, e.g. PyAV / `faster-whisper`, rather than assuming defaults work).

## 5. Windows / PM2 Rules
- Never spawn `cmd.exe` directly under PM2 on Windows (it flashes/opens visible console popup windows). Launch Node scripts directly and wrap Python processes with `windowsHide: true, shell: false`.
- Only register optional services (like LiveKit `token-server` / `voice-agent`) in `ecosystem.config.js` when their required credentials are actually configured, and use `agent.py start` (not `agent.py dev` watcher) under PM2.
