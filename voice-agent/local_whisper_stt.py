"""
LocalWhisperSTT — Fast bilingual (ID/EN auto-detect) LiveKit STT plugin using faster-whisper.

Uses anti-aliased polyphase resampling (48kHz WebRTC -> 16kHz Whisper) so speech
clarity is preserved, auto-detects Indonesian/English when STT_LANGUAGE=auto,
and runs on CUDA (int8_float16) when available with automatic CPU int8 fallback.
"""
from __future__ import annotations

import asyncio
import logging
import math
import threading
import time
from typing import Optional

import numpy as np
from livekit import rtc
from livekit.agents import APIConnectOptions, stt
from livekit.agents.utils import AudioBuffer, merge_frames

logger = logging.getLogger("local_whisper_stt")


def _resample_to_16k(audio_f32: np.ndarray, sample_rate: int) -> np.ndarray:
    """Anti-aliased polyphase resampling to 16 kHz for Whisper."""
    if sample_rate == 16000 or len(audio_f32) == 0:
        return audio_f32
    try:
        from scipy.signal import resample_poly

        g = math.gcd(16000, int(sample_rate))
        up = 16000 // g
        down = int(sample_rate) // g
        return resample_poly(audio_f32, up, down).astype(np.float32, copy=False)
    except Exception:
        duration = len(audio_f32) / float(sample_rate)
        target_len = max(1, int(round(duration * 16000)))
        x_old = np.linspace(0.0, 1.0, len(audio_f32), endpoint=False)
        x_new = np.linspace(0.0, 1.0, target_len, endpoint=False)
        return np.interp(x_new, x_old, audio_f32).astype(np.float32)


def _normalize_speech_audio(audio_f32: np.ndarray, sample_rate: int = 16000) -> np.ndarray:
    """Remove DC offset, trim excessive dead silence with generous padding, and normalize quiet mic speech."""
    if len(audio_f32) == 0:
        return audio_f32

    out = audio_f32.astype(np.float32, copy=True)
    out -= float(np.mean(out))

    # Trim extreme leading/trailing near-zero padding while preserving 250ms margins
    pad = int(0.25 * sample_rate)
    if len(out) > pad * 3:
        active = np.flatnonzero(np.abs(out) > 0.002)
        if len(active) > 0:
            start = max(0, int(active[0]) - pad)
            end = min(len(out), int(active[-1]) + pad)
            out = out[start:end]

    # Normalize quiet headset/laptop mics toward ~-19 dBFS RMS without boosting pure silence
    rms = float(np.sqrt(np.mean(out * out))) if len(out) > 0 else 0.0
    if rms > 0.002:
        gain = min(8.0, 0.11 / rms)
        if gain > 1.15:
            out *= gain
        peak = float(np.max(np.abs(out)))
        if peak > 0.95:
            out *= 0.95 / peak

    return out


class LocalWhisperSTT(stt.STT):
    ALLOWED_AUTO_LANGUAGES = {"id", "en", "ms"}
    BILINGUAL_PROMPT = (
        "Percakapan santai bilingual Bahasa Indonesia dan English dengan AURA di ASE Lab. "
        "Contoh: gimana cara solve soal LeetCode Two Sum, reverse string palindrome, "
        "hash map, array, algorithm, Python, debugging, paper arXiv, Semantic Scholar, "
        "RAG, fine-tuning, dan LLM."
    )
    ENGLISH_PROMPT = (
        "Natural English conversation with AURA at ASE Lab about software engineering, "
        "coding interviews, LeetCode, Two Sum, palindrome, reverse string, algorithms, "
        "Python, RAG, fine-tuning, LLM, and arXiv research papers."
    )

    def __init__(
        self,
        *,
        model_size: str = "small",
        language: str = "id",
        fallback_language: str = "id",
        device: str = "cpu",
        compute_type: str = "int8",
        beam_size: int = 5,
        cpu_threads: int = 8,
    ):
        super().__init__(
            capabilities=stt.STTCapabilities(streaming=False, interim_results=False)
        )
        self._model_size = model_size
        self._language = (language or "id").strip().lower()
        self._fallback_language = (fallback_language or "id").strip().lower()
        self._device = device
        self._compute_type = compute_type
        self._beam_size = beam_size
        self._cpu_threads = cpu_threads
        self._model = None
        self._lock = threading.Lock()

    def set_language(self, language: str) -> str:
        """Update STT language live ('id', 'en', or 'auto')."""
        norm = (language or "id").strip().lower()
        if norm not in ("id", "en", "auto", "multi"):
            norm = "id"
        if norm == "multi":
            norm = "auto"
        with self._lock:
            self._language = norm
        logger.info(f"LocalWhisperSTT language set to '{norm}'")
        return norm

    def _resolve_lang_arg(self, override: Optional[str] = None) -> Optional[str]:
        lang = (override or self._language or "id").strip().lower()
        if not lang or lang in ("auto", "multi"):
            return None
        return lang

    def _load_whisper(self, device: str, compute_type: str):
        from faster_whisper import WhisperModel

        try:
            return WhisperModel(
                self._model_size,
                device=device,
                compute_type=compute_type,
                cpu_threads=self._cpu_threads,
                local_files_only=True,
            )
        except Exception:
            return WhisperModel(
                self._model_size,
                device=device,
                compute_type=compute_type,
                cpu_threads=self._cpu_threads,
            )

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                t0 = time.perf_counter()
                logger.info(
                    f"Loading faster-whisper '{self._model_size}' "
                    f"(lang={self._language}, device={self._device}, compute={self._compute_type}, threads={self._cpu_threads})..."
                )
                try:
                    self._model = self._load_whisper(self._device, self._compute_type)
                except Exception as gpu_err:
                    if self._device != "cpu":
                        logger.warning(
                            f"faster-whisper failed on {self._device} ({gpu_err}); falling back to CPU int8."
                        )
                        self._device = "cpu"
                        self._compute_type = "int8"
                        self._model = self._load_whisper("cpu", "int8")
                    else:
                        raise
                logger.info(
                    f"Local faster-whisper ready on {self._device} in {time.perf_counter() - t0:.2f}s."
                )
        return self._model

    def warmup(self) -> None:
        model = self._ensure_model()
        silence = np.zeros(8000, dtype=np.float32)
        list(
            model.transcribe(
                silence,
                language=self._resolve_lang_arg(),
                beam_size=1,
                vad_filter=False,
            )[0]
        )

    def _transcribe_sync(self, audio_f32: np.ndarray, language: Optional[str]) -> tuple[str, str]:
        t0 = time.perf_counter()
        model = self._ensure_model()
        lang_arg = self._resolve_lang_arg(language)
        prompt = self.BILINGUAL_PROMPT if lang_arg in (None, "id") else self.ENGLISH_PROMPT
        segments, info = model.transcribe(
            audio_f32,
            language=lang_arg,
            initial_prompt=prompt,
            beam_size=self._beam_size,
            best_of=1,
            temperature=(0.0, 0.2),
            vad_filter=False,
            condition_on_previous_text=False,
            without_timestamps=True,
            no_speech_threshold=0.6,
            compression_ratio_threshold=2.2,
            log_prob_threshold=-1.0,
        )
        detected = (getattr(info, "language", None) or lang_arg or self._fallback_language).lower()
        prob = float(getattr(info, "language_probability", 1.0) or 0.0)

        # In auto mode, never allow Whisper to hallucinate unrelated languages (ja/ko/zh/ar/cy/etc.):
        # if the detected language is outside ID/EN/MS or low-confidence, re-run locked to fallback_language.
        if lang_arg is None and (detected not in self.ALLOWED_AUTO_LANGUAGES or prob < 0.55):
            logger.info(
                f"STT auto-detect rejected '{detected}' (p={prob:.2f}); re-transcribing with '{self._fallback_language}'."
            )
            segments, info = model.transcribe(
                audio_f32,
                language=self._fallback_language,
                initial_prompt=self.BILINGUAL_PROMPT,
                beam_size=self._beam_size,
                best_of=1,
                temperature=(0.0, 0.2),
                vad_filter=False,
                condition_on_previous_text=False,
                without_timestamps=True,
                no_speech_threshold=0.6,
                compression_ratio_threshold=2.2,
                log_prob_threshold=-1.0,
            )
            detected = self._fallback_language

        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        logger.info(f"STT ({(time.perf_counter() - t0)*1000:.0f}ms, {detected}): {text}")
        return text, detected

    async def _recognize_impl(
        self,
        buffer: AudioBuffer,
        *,
        language: Optional[str] = None,
        conn_options: APIConnectOptions = APIConnectOptions(),
    ) -> stt.SpeechEvent:
        frame: rtc.AudioFrame = merge_frames(buffer)
        pcm16 = np.frombuffer(frame.data, dtype=np.int16)
        if frame.num_channels > 1:
            pcm16 = pcm16.reshape(-1, frame.num_channels).mean(axis=1).astype(np.int16)

        audio_f32 = pcm16.astype(np.float32) / 32768.0
        audio_f32 = _resample_to_16k(audio_f32, frame.sample_rate)
        audio_f32 = _normalize_speech_audio(audio_f32, 16000)

        text, detected_lang = await asyncio.to_thread(self._transcribe_sync, audio_f32, language)

        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[
                stt.SpeechData(
                    language=detected_lang,
                    text=text,
                    confidence=0.9 if text else 0.0,
                )
            ],
        )
