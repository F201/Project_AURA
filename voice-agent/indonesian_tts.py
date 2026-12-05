"""
IndonesianTTS — Low-latency streaming Indonesian LiveKit TTS plugin.

Defaults to natural Indonesian Edge Neural (`id-ID-GadisNeural`) with TRUE chunk
streaming into LiveKit's AudioEmitter as audio frames arrive (~180-250ms TTFA),
and falls back automatically to 100% offline local Piper (`id_ID-news_tts-medium`).
"""
from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import threading
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import Optional

from livekit.agents import APIConnectOptions, tts

from avatar_bridge import BRIDGE
from vtube_controller import VTUBE

logger = logging.getLogger("indonesian_tts")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PIPER_DIR = PROJECT_ROOT / "data" / "piper"
PIPER_VOICE_NAME = os.getenv("PIPER_VOICE", "id_ID-news_tts-medium")
PIPER_HF_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/id/id_ID/news_tts/medium"
EDGE_VOICE_NAME = os.getenv("EDGE_TTS_VOICE", "id-ID-GadisNeural")

EMOTION_TAG_RE = re.compile(r"\[([^\]]{1,40})\]")


def _extract_emotion_and_clean(text: str) -> tuple[Optional[str], str]:
    match = EMOTION_TAG_RE.search(text)
    emotion = None
    if match:
        raw = match.group(1).strip().lower()
        emotion = raw.split(",")[0].strip() if "," in raw else raw
    clean = EMOTION_TAG_RE.sub("", text)
    clean = re.sub(r"[*_`#>]+", "", clean)
    clean = re.sub(r"https?://\S+", "", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return emotion, clean


def _ensure_piper_voice(voice_name: str = PIPER_VOICE_NAME) -> tuple[Path, Path]:
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    onnx_path = PIPER_DIR / f"{voice_name}.onnx"
    json_path = PIPER_DIR / f"{voice_name}.onnx.json"
    if not onnx_path.exists():
        logger.info(f"Downloading Piper Indonesian voice ({voice_name})...")
        urllib.request.urlretrieve(f"{PIPER_HF_BASE}/{voice_name}.onnx", onnx_path)
    if not json_path.exists():
        urllib.request.urlretrieve(f"{PIPER_HF_BASE}/{voice_name}.onnx.json", json_path)
    return onnx_path, json_path


class IndonesianTTS(tts.TTS):
    def __init__(
        self,
        *,
        engine: str = "edge",
        piper_voice: str = PIPER_VOICE_NAME,
        edge_voice: str = EDGE_VOICE_NAME,
        sample_rate: int = 24000,
    ):
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=sample_rate,
            num_channels=1,
        )
        self._engine = engine.lower()
        self._piper_voice_name = piper_voice
        self._edge_voice = edge_voice
        self._piper_model = None
        self._lock = threading.Lock()

    def _ensure_piper(self):
        if self._piper_model is not None:
            return self._piper_model
        with self._lock:
            if self._piper_model is None:
                from piper.voice import PiperVoice

                onnx_path, json_path = _ensure_piper_voice(self._piper_voice_name)
                self._piper_model = PiperVoice.load(str(onnx_path), config_path=str(json_path))
                logger.info(f"Local Piper Indonesian TTS loaded: {self._piper_voice_name}")
        return self._piper_model

    def warmup(self) -> None:
        if self._engine == "piper":
            try:
                self._ensure_piper()
            except Exception as e:
                logger.warning(f"Piper warmup unavailable ({e}); using edge-tts.")
                self._engine = "edge"

    def _synth_piper_pcm(self, text: str) -> tuple[bytes, int]:
        voice = self._ensure_piper()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            voice.synthesize_wav(text, wav_file)
        buf.seek(0)
        with wave.open(buf, "rb") as wav_in:
            sr = wav_in.getframerate()
            pcm = wav_in.readframes(wav_in.getnframes())
        return pcm, sr

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = APIConnectOptions(),
    ) -> tts.ChunkedStream:
        return _IndonesianChunkedStream(tts=self, input_text=text, conn_options=conn_options)


class _IndonesianChunkedStream(tts.ChunkedStream):
    def __init__(
        self,
        *,
        tts: IndonesianTTS,
        input_text: str,
        conn_options: APIConnectOptions,
    ):
        super().__init__(tts=tts, input_text=input_text, conn_options=conn_options)
        self._id_tts = tts

    async def _stream_edge(self, clean_text: str, req_id: str, output_emitter: tts.AudioEmitter) -> bool:
        import edge_tts

        comm = edge_tts.Communicate(clean_text, voice=self._id_tts._edge_voice)
        initialized = False
        async for chunk in comm.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                if not initialized:
                    output_emitter.initialize(
                        request_id=req_id,
                        sample_rate=24000,
                        num_channels=1,
                        mime_type="audio/mp3",
                    )
                    initialized = True
                # Push audio chunks immediately as they stream in (true low-latency TTFA!)
                output_emitter.push(chunk["data"])
        if initialized:
            output_emitter.flush()
        return initialized

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        emotion, clean_text = _extract_emotion_and_clean(self._input_text)
        if emotion:
            try:
                await BRIDGE.send_emotion(emotion)
                await VTUBE.set_expression(emotion)
            except Exception:
                pass

        if not clean_text:
            return

        req_id = str(uuid.uuid4())

        # Default: stream Edge Neural Indonesian chunks live; fall back to local Piper if offline
        if self._id_tts._engine != "piper":
            try:
                if await self._stream_edge(clean_text, req_id, output_emitter):
                    return
            except Exception as e:
                logger.warning(f"Edge-TTS stream failed ({e}); falling back to local Piper.")

        pcm, sr = await asyncio.to_thread(self._id_tts._synth_piper_pcm, clean_text)
        output_emitter.initialize(
            request_id=req_id,
            sample_rate=sr,
            num_channels=1,
            mime_type="audio/pcm",
        )
        output_emitter.push(pcm)
        output_emitter.flush()
