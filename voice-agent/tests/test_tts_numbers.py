"""Unit tests for Qwen3-TTS number-to-words normalization and speech-synced expression queue."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aura_tts import (
    AuraTTS,
    _is_mostly_english,
    _normalize_numbers_for_tts,
)


def test_indonesian_year_and_percentage_normalization():
    out = _normalize_numbers_for_tts('Paper Kim et al. 2026 mencatat akurasi 99.9% di produksi.', is_english=False)
    assert "2026" not in out
    assert "99.9%" not in out
    assert "dua ribu dua puluh enam" in out
    assert "sembilan puluh sembilan koma sembilan persen" in out


def test_english_year_and_decimal_normalization():
    out = _normalize_numbers_for_tts("In 2026, reliability reached 99.5% with 3.14 seconds latency.", is_english=True)
    assert "twenty twenty six" in out
    assert "ninety nine point five percent" in out
    assert "three point fourteen" in out


def test_language_detection_id_vs_en():
    assert _is_mostly_english("The paper shows that this approach is better for production.") is True
    assert _is_mostly_english("Menurut kamu approach yang bagus itu fine tuning atau RAG?") is False


def test_expression_queue_fifo_per_sentence_and_cues():
    plugin = AuraTTS(ref_audio="dummy.pt", language="Auto")
    assert plugin.pop_expression_for_text("Halo!") is None

    # Uncued beats pop strictly FIFO (one beat per sentence)
    plugin.queue_expression(["pupil_shrink"], 3.5)
    plugin.queue_expression(["sad"], 4.0)
    plugin.queue_expression(["smile"], 5.0)
    assert plugin.pop_expression_for_text("Aduh kaget!") == (["pupil_shrink"], 3.5)
    # Sub-chunk of the same sentence (allow_uncued=False) must NOT steal beat 2
    assert plugin.pop_expression_for_text("lanjutan kalimat pertama", allow_uncued=False) is None
    assert plugin.pop_expression_for_text("Sedih banget tadi.") == (["sad"], 4.0)
    assert plugin.pop_expression_for_text("Tapi sekarang senang!") == (["smile"], 5.0)
    assert plugin.pop_expression_for_text("Selesai.") is None


def test_expression_queue_cue_matching_and_clear():
    plugin = AuraTTS(ref_audio="dummy.pt", language="Auto")
    plugin.queue_expression(["pupil_shrink"], 3.0, cue="hantu")
    plugin.queue_expression(["sad"], 3.5, cue="paper ditolak")
    plugin.queue_expression(["smile"], 4.5, cue="akhirnya keterima")

    # Cue match fires the right beat even on sub-chunks (allow_uncued=False)
    assert plugin.pop_expression_for_text("Tiba-tiba ada hantu lewat!", allow_uncued=False) == (["pupil_shrink"], 3.0)
    # Even if Round 1 paraphrases a cue slightly, a new sentence (allow_uncued=True) advances FIFO cleanly
    assert plugin.pop_expression_for_text("Sedih banget naskahku belum lolos.") == (["sad"], 3.5)

    remaining = plugin.pop_all_remaining_expressions()
    assert remaining == [(["smile"], 4.5)]
    assert plugin.pop_all_remaining_expressions() == []

    plugin.queue_expression(["angry"], 4.0)
    plugin.clear_expressions()
    assert plugin.pop_pending_expression() is None


def test_whisper_stt_language_switch_and_auto_rejects_japanese():
    import numpy as np
    from types import SimpleNamespace
    from local_whisper_stt import LocalWhisperSTT

    stt_plugin = LocalWhisperSTT(model_size="base", language="auto", device="cpu", compute_type="int8")
    calls = []

    class FakeWhisperModel:
        def transcribe(self, audio, language=None, **kwargs):
            calls.append(language)
            if language is None:
                return ([SimpleNamespace(text="こんにちは")], SimpleNamespace(language="ja", language_probability=0.92))
            return ([SimpleNamespace(text="Halo Aura")], SimpleNamespace(language=language, language_probability=0.98))

    stt_plugin._model = FakeWhisperModel()
    text, lang = stt_plugin._transcribe_sync(np.zeros(1600, dtype=np.float32), None)
    assert calls == [None, "id"]
    assert lang == "id"
    assert text == "Halo Aura"

    assert stt_plugin.set_language("en") == "en"
    calls.clear()
    text_en, lang_en = stt_plugin._transcribe_sync(np.zeros(1600, dtype=np.float32), None)
    assert calls == ["en"]
    assert lang_en == "en"
    assert text_en == "Halo Aura"
