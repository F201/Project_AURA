import os
import re
import json
import uuid
import logging
import asyncio
import threading
from typing import Annotated

from dotenv import load_dotenv

# Never route local LiveKit / AI service traffic through stale shell proxies or missing temp CA bundles
for _proxy_var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    _val = os.environ.get(_proxy_var, "")
    if "127.0.0.1" in _val or "localhost" in _val:
        os.environ.pop(_proxy_var, None)
for _ca_var in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
    _ca_val = os.environ.get(_ca_var, "")
    if _ca_val and not os.path.exists(_ca_val):
        os.environ.pop(_ca_var, None)
os.environ.setdefault("NO_PROXY", "localhost,127.0.0.1,::1")

import aiohttp
import torch
from livekit import agents, rtc
from livekit.agents import AgentSession, Agent, room_io, llm, stt, tts, StopResponse, TurnHandlingOptions
from livekit.plugins import noise_cancellation, silero, deepgram, openai, cartesia

from vtube_controller import VTUBE
from avatar_bridge import BRIDGE
from indonesian_tts import IndonesianTTS
from local_whisper_stt import LocalWhisperSTT

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.normpath(os.path.join(BASE_DIR, "..", ".env"))

if not os.path.exists(ENV_PATH):
    ENV_PATH = os.path.join(BASE_DIR, ".env")

load_dotenv(ENV_PATH)

# Setup Logger
logging.basicConfig(level=logging.INFO)
logging.getLogger("hpack").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("torio").setLevel(logging.WARNING)
logging.getLogger("asyncio").setLevel(logging.WARNING)
logger = logging.getLogger("aura-agent")
logger.info(f"Loaded .env from: {ENV_PATH}")

# Configuration (Indonesian defaults + lightweight local models)
DEEPGRAM_KEY   = os.getenv("DEEPGRAM_API_KEY")
CARTESIA_KEY   = os.getenv("CARTESIA_API_KEY")
AI_SERVICE_URL = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8001/api/v1/chat/voice")
_parsed        = AI_SERVICE_URL.split("/api/v1")[0]
BACKEND_URL    = _parsed  # e.g. http://127.0.0.1:8001
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "aura-internal-secret")

STT_TYPE         = os.getenv("STT_TYPE", "whisper").lower()
STT_LANGUAGE     = os.getenv("STT_LANGUAGE", "id")
STT_MODEL        = os.getenv("STT_MODEL", "small")
STT_DEVICE       = os.getenv("STT_DEVICE", "cpu")
STT_COMPUTE_TYPE = os.getenv("STT_COMPUTE_TYPE", "int8")
STT_BEAM_SIZE    = int(os.getenv("STT_BEAM_SIZE", "5"))
STT_CPU_THREADS  = int(os.getenv("STT_CPU_THREADS", "8"))

TTS_TYPE         = os.getenv("TTS_TYPE", "qwen").lower()
TTS_LANGUAGE     = os.getenv("TTS_LANGUAGE", "id")

# Pre-create local Whisper singleton so it's warm before the first call joins
LOCAL_STT_SINGLETON = (
    LocalWhisperSTT(
        model_size=STT_MODEL,
        language=STT_LANGUAGE,
        device=STT_DEVICE,
        compute_type=STT_COMPUTE_TYPE,
        beam_size=STT_BEAM_SIZE,
        cpu_threads=STT_CPU_THREADS,
    )
    if STT_TYPE != "deepgram" or not DEEPGRAM_KEY
    else None
)

if TTS_TYPE in ("piper", "edge"):
    TTS_PLUGIN = IndonesianTTS(engine=TTS_TYPE)
    logger.info(f"Indonesian TTS initialized (engine={TTS_TYPE}, default language=id).")
elif TTS_TYPE == "cartesia":
    logger.info(f"Using Cartesia Cloud TTS (Sonic-3, language={TTS_LANGUAGE})")
    TTS_PLUGIN = cartesia.TTS(
        model="sonic-3",
        voice=os.getenv("CARTESIA_VOICE_ID", "f786b574-daa5-4673-aa0c-cbe3e8534c02"),
        language=TTS_LANGUAGE,
        api_key=CARTESIA_KEY,
    )
elif TTS_TYPE == "qwen":
    from aura_tts import AuraTTS
    ref_prompt_path = os.path.join(BASE_DIR, 'resources', 'voice', 'aura_voice_xvec.pt')
    TTS_PLUGIN = AuraTTS(
        model_name="Qwen/Qwen3-TTS-12Hz-0.6B-Base",
        ref_audio=ref_prompt_path,
        ref_text="",
        language=os.getenv("QWEN_TTS_LANGUAGE", "Auto"),
        dtype=torch.bfloat16,
        max_seq_len=int(os.getenv("QWEN_TTS_MAX_SEQ_LEN", "256")),
    )
    logger.info("Local Qwen3 TTS singleton created.")
else:
    logger.info("Using OpenAI Cloud TTS")
    TTS_PLUGIN = openai.TTS()

_tts_ready_event = threading.Event()
_warmup_lock = threading.Lock()
_warmup_started = False
_tts_stage = "Loading voice engine..."

def _do_tts_warmup():
    global _tts_stage
    logger.info("Background STT + TTS warmup started...")
    try:
        if LOCAL_STT_SINGLETON is not None:
            _tts_stage = "Loading speech recognition (Whisper)..."
            LOCAL_STT_SINGLETON.warmup()
        if hasattr(TTS_PLUGIN, 'warmup'):
            _tts_stage = (
                "Loading Qwen3-TTS & capturing CUDA graphs..."
                if TTS_TYPE == "qwen"
                else "Warming up voice synthesizer..."
            )
            TTS_PLUGIN.warmup()
        _tts_stage = "Ready"
        logger.info("Background STT + TTS warmup complete.")
    except Exception as e:
        _tts_stage = "Ready"
        logger.error(f"Background warmup failed: {e}")
    finally:
        _tts_ready_event.set()

def prewarm(proc: agents.JobProcess):
    global _warmup_started
    with _warmup_lock:
        if _warmup_started:
            return
        _warmup_started = True
    logger.info("Prewarming worker process (scheduling single background STT + TTS warmup)...")
    try:
        threading.Thread(target=_do_tts_warmup, daemon=True).start()
    except Exception as e:
        logger.error(f"Could not start background prewarm: {e}")
        _tts_ready_event.set()


class AiServiceLLMStream(llm.LLMStream):
    def __init__(self, llm_instance: llm.LLM, chat_ctx: llm.ChatContext, tools: list[llm.Tool], conn_options: agents.APIConnectOptions, endpoint: str, auth_token: str, identity: str, conversation_id: str):
        super().__init__(llm_instance, chat_ctx=chat_ctx, tools=tools, conn_options=conn_options)
        self._endpoint = endpoint
        self._auth_token = auth_token
        self._identity = identity
        self._conversation_id = conversation_id
        self._session: aiohttp.ClientSession | None = None
        self._resp: aiohttp.ClientResponse | None = None
        self._closed = False

    async def _run(self) -> None:
        try:
            last_msg = None
            messages = list(self.chat_ctx.messages())
            for i in range(len(messages) - 1, -1, -1):
                m = messages[i]
                if m.role == "user" and m.text_content:
                    last_msg = m.text_content
                    break

            if not last_msg:
                last_msg = "Hello"

            headers = {
                "X-Internal-API-Key": self._auth_token,
                "Authorization": f"Bearer {self._auth_token}",
                "Content-Type": "application/json",
            }
            
            payload = {
                "message": str(last_msg),
                "stream": True,
                "identity": self._identity,
                "conversation_id": self._conversation_id
            }

            if hasattr(TTS_PLUGIN, "clear_expressions"):
                TTS_PLUGIN.clear_expressions()

            self._session = aiohttp.ClientSession()
            expression_sent = False
            emitted_any_text = False
            searching_active = False
            async with self._session.post(self._endpoint, headers=headers, json=payload) as resp:
                self._resp = resp
                resp.raise_for_status()
                async for line in resp.content:
                    line = line.decode('utf-8').strip()
                    if line.startswith("data: "):
                        data_str = line[6:]
                        if data_str == "[DONE]":
                            break
                        try:
                            data = json.loads(data_str)
                            ev_type = data.get("type")
                            if ev_type == "status":
                                status_msg = (data.get("message") or "").strip()
                                if status_msg:
                                    searching_active = True
                                    logger.info(f"[BRIDGE] Research status -> {status_msg}")
                                    asyncio.create_task(BRIDGE.send_status("searching", status_msg))
                                continue
                            if ev_type == "expression":
                                exprs = data.get("expressions") or []
                                dur = float(data.get("duration", 4.5))
                                cue = (data.get("cue") or "").strip()
                                expression_sent = True
                                if hasattr(TTS_PLUGIN, "queue_expression"):
                                    cue_log = f", cue='{cue}'" if cue else ""
                                    logger.info(f"[BRIDGE] Queued expression beat -> {exprs} ({dur:.1f}s{cue_log})")
                                    TTS_PLUGIN.queue_expression(exprs, dur, cue=cue)
                                elif not exprs or "neutral" in exprs:
                                    asyncio.create_task(BRIDGE.send_neutral())
                                    asyncio.create_task(VTUBE.reset_to_neutral())
                                else:
                                    asyncio.create_task(BRIDGE.send_expression(exprs, duration=dur))
                                    asyncio.create_task(VTUBE.set_expression(exprs[0]))
                                continue
                            if ev_type == "emotion":
                                emo = data.get("emotion", "neutral")
                                if emo and emo != "neutral" and not expression_sent:
                                    if hasattr(TTS_PLUGIN, "queue_expression"):
                                        logger.info(f"[BRIDGE] Queued fallback emotion -> [{emo}]")
                                        TTS_PLUGIN.queue_expression([emo], 4.5)
                                    else:
                                        asyncio.create_task(BRIDGE.send_expression([emo], duration=4.5))
                                        asyncio.create_task(VTUBE.set_expression(emo))
                                continue

                            text = data.get("text", "")
                            if text:
                                emitted_any_text = True
                                delta = llm.ChoiceDelta(role="assistant", content=text)
                                chunk = llm.ChatChunk(id=str(uuid.uuid4()), delta=delta)
                                self._event_ch.send_nowait(chunk)
                        except Exception as parse_err:
                            logger.debug(f"SSE parse error: {parse_err}")

            if not emitted_any_text and not self._closed:
                logger.warning("AiServiceLLMStream received 0 text chunks; emitting fallback reply.")
                if searching_active:
                    asyncio.create_task(BRIDGE.send_status("ready", "Live Interaction"))
                fallback_delta = llm.ChoiceDelta(role="assistant", content="Maaf, bisa diulangi sebentar?")
                self._event_ch.send_nowait(llm.ChatChunk(id=str(uuid.uuid4()), delta=fallback_delta))
        except asyncio.CancelledError:
            logger.info("AiServiceLLMStream task was cancelled. Aborting HTTP stream.")
            raise
        except Exception as e:
            if self._closed:
                return
            logger.error(f"AiServiceLLMStream unexpected error: {e}")
            delta = llm.ChoiceDelta(role="assistant", content=f" [sad] Network error: {e}")
            self._event_ch.send_nowait(llm.ChatChunk(id=str(uuid.uuid4()), delta=delta))
        finally:
            if self._session:
                await self._session.close()
                self._session = None
            self._resp = None

    async def aclose(self) -> None:
        self._closed = True
        if self._resp:
            try:
                self._resp.close()
            except Exception:
                pass
        if self._session:
            try:
                await self._session.close()
            except Exception:
                pass
        await super().aclose()

class AiServiceLLM(llm.LLM):
    def __init__(self, endpoint: str, auth_token: str, identity: str, conversation_id: str):
        super().__init__()
        self._endpoint = endpoint
        self._auth_token = auth_token
        self._identity = identity
        self._conversation_id = conversation_id

    def chat(self, *, chat_ctx: llm.ChatContext, tools: list[llm.Tool] | None = None, conn_options: agents.APIConnectOptions | None = None, **kwargs) -> llm.LLMStream:
        return AiServiceLLMStream(
            llm_instance=self,
            chat_ctx=chat_ctx,
            tools=tools or [],
            conn_options=conn_options or agents.APIConnectOptions(),
            endpoint=self._endpoint,
            auth_token=self._auth_token,
            identity=self._identity,
            conversation_id=self._conversation_id
        )

class AURAAssistant(Agent):
    def __init__(
        self,
        *,
        conversation_id=None,
        user_identity: str = "aura-user",
        initial_chat_ctx: "llm.ChatContext | None" = None,
        llm: llm.LLM,
        tts: tts.TTS,
    ) -> None:
        super().__init__(instructions="", chat_ctx=initial_chat_ctx, llm=llm, tts=tts)
        
        self._conversation_id      = conversation_id
        self._user_identity        = user_identity
        self._vtube_connected      = False
        self._last_user_text       = ""
        self._user_turns_count     = 0
        self._last_activity_time   = asyncio.get_event_loop().time()
        self._last_aura_spoke_time = asyncio.get_event_loop().time()

    def reset_activity(self):
        self._last_activity_time = asyncio.get_event_loop().time()

    async def on_enter(self):
        self._vtube_connected = await VTUBE.connect()

    async def on_exit(self):
        await VTUBE.disconnect()
        BRIDGE.set_room(None)

    async def on_user_turn_started(self) -> None:
        self.reset_activity()

    async def on_user_turn_completed(self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage) -> None:
        self.reset_activity()
        text = (new_message.text_content or "").strip()
        
        if not text or not re.search(r'[a-zA-Z0-9\u3040-\u309f\u30a0-\u30ff\u4e00-\u9faf]', text):
            logger.info("Ignoring empty user turn / false VAD trigger.")
            raise StopResponse()
            
        self._last_user_text = text
        self._user_turns_count += 1
        await super().on_user_turn_completed(turn_ctx, new_message)

    async def llm_chat(self, chat_ctx, **kwargs):
        self.reset_activity()
        await VTUBE.start_turn()
        async for chunk in super().llm_chat(chat_ctx, **kwargs):
            yield chunk

    async def on_agent_speech_committed(self, msg: llm.ChatMessage) -> None:
        self.reset_activity()
        self._last_aura_spoke_time = asyncio.get_event_loop().time()
        self._last_user_text = ""

async def voice_session(ctx: agents.JobContext):
    logger.info(f"Voice session starting (Job assigned) for room: {ctx.room.name}")

    # Connect to room immediately so the UI receives live CUDA / voice warmup status
    await ctx.connect()
    BRIDGE.set_room(ctx.room)
    logger.info(f"User connected: {ctx.room.name}")

    stt_state = {"plugin": LOCAL_STT_SINGLETON, "lang": STT_LANGUAGE}

    def _map_deepgram_lang(lang: str) -> str:
        norm = (lang or "id").strip().lower()
        if norm in ("auto", "multi"):
            return "multi"
        if norm in ("en", "en-us", "en-gb"):
            return "en"
        return "id"

    @ctx.room.on("data_received")
    def _on_data_received(packet: rtc.DataPacket):
        try:
            raw = packet.data.decode("utf-8") if isinstance(packet.data, (bytes, bytearray)) else str(packet.data)
            msg = json.loads(raw)
            if msg.get("type") == "stt_language":
                new_lang = str(msg.get("language") or "id").strip().lower()
                stt_state["lang"] = new_lang
                plugin = stt_state.get("plugin")
                if plugin is not None:
                    if hasattr(plugin, "set_language"):
                        applied = plugin.set_language(new_lang)
                        logger.info(f"[STT] Live language switch from client -> {applied}")
                    elif hasattr(plugin, "update_options"):
                        dg_lang = _map_deepgram_lang(new_lang)
                        plugin.update_options(language=dg_lang)
                        logger.info(f"[STT] Live Deepgram nova-3 language switch -> {dg_lang}")
        except Exception as data_err:
            logger.debug(f"Ignored data packet: {data_err}")

    if not _tts_ready_event.is_set():
        logger.info("Waiting for background TTS/CUDA warmup to finish (streaming status to UI)...")
        wait_start = asyncio.get_event_loop().time()
        while not _tts_ready_event.is_set():
            await BRIDGE.send_status("loading_voice", _tts_stage)
            if asyncio.get_event_loop().time() - wait_start > 90.0:
                logger.warning("TTS warmup timed out after 90s, proceeding anyway...")
                break
            await asyncio.sleep(1.2)
        await BRIDGE.send_status("ready", "Live Interaction")
        logger.info("TTS warmup finished, voice session ready.")
    else:
        await BRIDGE.send_status("ready", "Live Interaction")

    vtube_connected = await VTUBE.connect()
    if vtube_connected:
        logger.info("VTube Studio connected")

    user_identity = "aura-user"  
    conversation_id_str = None

    found_identity = False
    for i in range(300):
        if ctx.job and getattr(ctx.job, 'participant', None):
            if ctx.job.participant.identity:
                user_identity = ctx.job.participant.identity
                found_identity = True
                if ctx.job.participant.metadata:
                    try:
                        meta = json.loads(ctx.job.participant.metadata)
                        conversation_id_str = meta.get("conversation_id")
                    except: pass
        
        if not found_identity:
            participants = [p for p in ctx.room.remote_participants.values() if not p.identity.startswith("agent-")]
            if participants:
                p = participants[0]
                user_identity = p.identity
                found_identity = True
                if p.metadata:
                    try:
                        meta = json.loads(p.metadata)
                        conversation_id_str = meta.get("conversation_id")
                    except: pass

        if found_identity:
            if conversation_id_str:
                break
            if i > 10: 
                break
        
        if i % 20 == 0:
            logger.info("Waiting for participant to join room and reveal identity...")
        await asyncio.sleep(0.1)

    logger.info(f"Resolved identity: '{user_identity}', conversation: '{conversation_id_str}'")

    session_endpoint = f"{BACKEND_URL}/api/v1/memory/session"
    conversation_id = None
    facts = ""

    try:
        headers = {
            "Authorization": f"Bearer {INTERNAL_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "identity": user_identity,
            "title": f"Voice Session: {user_identity}"
        }
        async with aiohttp.ClientSession() as http_sess:
            async with http_sess.post(session_endpoint, headers=headers, json=payload) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    conversation_id = data.get("conversation_id")
                    facts = data.get("long_term_memory", "")
                    logger.info(f"Centralized session established: conv={conversation_id}")
                else:
                    body = await resp.text()
                    logger.error(f"Failed to establish centralized session: {resp.status}. Body: {body}")
    except Exception as e:
        logger.error(f"Error calling centralized session endpoint: {e}")

    is_returning_user = bool(facts.strip())
    
    initial_chat_ctx = llm.ChatContext()
    BRIDGE.set_room(ctx.room)

    connector = aiohttp.TCPConnector(use_dns_cache=True, keepalive_timeout=120)
    stt_session = aiohttp.ClientSession(connector=connector)

    if STT_TYPE == "deepgram" and DEEPGRAM_KEY:
        dg_lang = _map_deepgram_lang(stt_state["lang"])
        logger.info(f"Using Deepgram STT (nova-3, language={dg_lang})")
        stt_plugin = deepgram.STT(
            model="nova-3",
            language=dg_lang,
            detect_language=False,
            smart_format=True,
            interim_results=True,
            api_key=DEEPGRAM_KEY,
            http_session=stt_session,
            keyterm=[
                "AURA", "ASE Lab", "arXiv", "Semantic Scholar", "Firecrawl",
                "LeetCode", "Two Sum", "palindrome", "reverse string",
                "software engineering", "fine-tuning", "RAG", "LLM", "halo", "riset",
            ],
        )
        stt_state["plugin"] = stt_plugin
    else:
        if STT_TYPE == "deepgram" and not DEEPGRAM_KEY:
            logger.warning("STT_TYPE=deepgram selected without DEEPGRAM_API_KEY; falling back to local faster-whisper (id).")
        active_stt_lang = stt_state["lang"]
        logger.info(f"Using Local faster-whisper STT (model={STT_MODEL}, language={active_stt_lang}, device={STT_DEVICE})")
        stt_plugin = LOCAL_STT_SINGLETON or LocalWhisperSTT(
            model_size=STT_MODEL,
            language=active_stt_lang,
            device=STT_DEVICE,
            compute_type=STT_COMPUTE_TYPE,
            beam_size=STT_BEAM_SIZE,
            cpu_threads=STT_CPU_THREADS,
        )
        stt_state["plugin"] = stt_plugin
        if hasattr(stt_plugin, "set_language"):
            stt_plugin.set_language(active_stt_lang)

    llm_plugin = AiServiceLLM(
        endpoint=AI_SERVICE_URL,
        auth_token=INTERNAL_API_KEY,
        identity=user_identity,
        conversation_id=str(conversation_id) if conversation_id else ""
    )

    agent_instance = AURAAssistant(
        conversation_id=conversation_id,
        user_identity=user_identity,
        initial_chat_ctx=initial_chat_ctx,
        llm=llm_plugin,
        tts=TTS_PLUGIN,
    )

    session = AgentSession(
        stt=stt_plugin,
        tts=TTS_PLUGIN,
        vad=silero.VAD.load(
            min_silence_duration=0.65,
            min_speech_duration=0.10,
            prefix_padding_duration=0.45,
        ),
        preemptive_generation=True,
        turn_handling=TurnHandlingOptions(
            interruption={
                "enabled": True,
                "mode": "vad",
                "min_words": 2,
                "min_duration": 0.45,
            }
        ),
    )

    @session.on("conversation_item_added")
    def _on_conversation_item_added(ev):
        item = getattr(ev, "item", None)
        if item is None:
            return
        role = getattr(item, "role", None)
        if role not in ("user", "assistant"):
            return
        text = (getattr(item, "text_content", None) or "").strip()
        if not text:
            return
        item_id = getattr(item, "id", None)
        asyncio.create_task(BRIDGE.send_transcript(role, text, item_id=item_id))

    await session.start(
        room=ctx.room,
        agent=agent_instance,
    )

    if vtube_connected:
        await VTUBE.set_expression("happy")

    instruction = (
        "Sapa pengguna dengan hangat dalam Bahasa Indonesia sebagai seseorang yang sudah kamu kenal di ASE Lab. "
        "Tunjukkan secara natural bahwa kamu masih mengingat mereka. Maksimal 1-2 kalimat."
        if is_returning_user else
        "Sapa pengguna dengan ramah dalam Bahasa Indonesia sebagai AURA, asisten riset dan maskot ASE Lab. "
        "Contoh: 'Halo! Aku AURA, asisten riset ASE Lab. Ada topik atau paper yang ingin kita bahas hari ini?'"
    )

    if ctx.room.remote_participants:
        logger.info("TTS ready, generating greeting via LLM")
        try:
            await session.generate_reply(instructions=instruction, allow_interruptions=False)
        except Exception as e:
            logger.warning(f"Could not deliver dynamic greeting: {e}")

    memory_extracted = False

    async def _extract_voice_memory() -> None:
        nonlocal memory_extracted
        if memory_extracted:
            return
        if not conversation_id or agent_instance._user_turns_count <= 0:
            return
        memory_extracted = True
        extract_url = f"{BACKEND_URL}/api/v1/memory/extract"
        headers = {
            "Authorization": f"Bearer {INTERNAL_API_KEY}",
            "X-Internal-API-Key": INTERNAL_API_KEY,
            "Content-Type": "application/json",
        }
        payload = {
            "conversation_id": str(conversation_id),
            "identity": user_identity,
        }
        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as mem_sess:
                async with mem_sess.post(extract_url, headers=headers, json=payload) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        logger.info(
                            f"Voice memory consolidated for '{user_identity}': "
                            f"{data.get('facts_saved', 0)} facts saved (conv={conversation_id})."
                        )
                    else:
                        body = await resp.text()
                        logger.warning(f"Voice memory extraction HTTP {resp.status}: {body[:200]}")
        except Exception as e:
            logger.warning(f"Voice memory extraction failed for '{user_identity}': {e}")

    def _on_participant_disconnected(participant):
        if getattr(participant, "identity", "").startswith("agent-"):
            return
        remaining_humans = [
            p for p in ctx.room.remote_participants.values()
            if not p.identity.startswith("agent-")
        ]
        if not remaining_humans:
            asyncio.create_task(_extract_voice_memory())

    ctx.room.on("participant_disconnected", _on_participant_disconnected)

    try:
        await asyncio.Event().wait()
    except asyncio.CancelledError:
        logger.info("Voice session cancelled by user/room.")
    finally:
        logger.info(f"Cleaning up session for {user_identity}...")
        try:
            await asyncio.shield(_extract_voice_memory())
        except Exception as e:
            logger.warning(f"Final voice memory extraction skipped: {e}")
        await stt_session.close()
        
        if vtube_connected:
            await VTUBE.reset_to_neutral()


if __name__ == "__main__":
    agents.cli.run_app(
        agents.WorkerOptions(
            entrypoint_fnc=voice_session,
            prewarm_fnc=prewarm,
        )
    )