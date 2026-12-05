"""
Live2D Avatar Expression Tool for Project AURA.

Exposes `set_avatar_expression` as a first-class LLM function call so AURA
directly drives the Live2D model (via LiveKit DataChannel -> CallOverlay ->
AvatarRenderer -> ExpressionLayer) and VTube Studio without relying on fragile
bracketed `[emotion]` text tags.
"""
from __future__ import annotations

from typing import Any

# Canonical expression names recognized by dashboard/src/components/AvatarRenderer.jsx
# (EXPRESSION_FILES) and dashboard/src/avatar/ExpressionDescriptors.js.
LIVE2D_EXPRESSIONS: list[str] = [
    "smile",
    "sad",
    "angry",
    "ghost",
    "ghost_nervous",
    "shadow",
    "pupil_shrink",
    "eyeshine_off",
    "blush",
    "embarrassed",
    "wink",
    "pouting",
    "pleading",
    "curious idle",
    "neutral",
]

_EXPRESSION_ALIASES: dict[str, str] = {
    # PascalCase / .exp3 file names (Project Delusion compatibility)
    "smilelock": "smile",
    "sadlock": "sad",
    "angry": "angry",
    "ghost": "ghost",
    "ghostchange": "ghost_nervous",
    "ghost_nervous": "ghost_nervous",
    "shadow": "shadow",
    "pupilshrink": "pupil_shrink",
    "pupil_shrink": "pupil_shrink",
    "eyeshineoff": "eyeshine_off",
    "eyeshine_off": "eyeshine_off",
    # Semantic aliases
    "smile": "smile",
    "happy": "smile",
    "joy": "smile",
    "excited": "smile",
    "cheerful": "smile",
    "warm": "smile",
    "sad": "sad",
    "worried": "sad",
    "disappointed": "sad",
    "crying": "sad",
    "mad": "angry",
    "annoyed": "angry",
    "scolding": "angry",
    "blush": "blush",
    "shy": "blush",
    "flustered": "blush",
    "embarrassed": "embarrassed",
    "nervous": "ghost_nervous",
    "awkward": "ghost_nervous",
    "confused": "ghost_nervous",
    "wink": "wink",
    "playful": "wink",
    "smug": "wink",
    "teasing": "wink",
    "pouting": "pouting",
    "sulky": "pouting",
    "pleading": "pleading",
    "curious": "curious idle",
    "curious idle": "curious idle",
    "curious_idle": "curious idle",
    "thinking": "curious idle",
    "serious": "shadow",
    "dramatic": "shadow",
    "deadpan": "eyeshine_off",
    "shocked": "pupil_shrink",
    "surprised": "pupil_shrink",
    "startled": "pupil_shrink",
    "neutral": "neutral",
    "calm": "neutral",
}

AVATAR_EXPRESSION_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "set_avatar_expression",
        "description": (
            "Trigger AURA's Live2D avatar facial expressions synchronized with her speech. "
            "Available expressions: "
            "'smile' (happy/warm smile), 'wink' (playful/smug), 'blush' (shy/flustered), "
            "'curious idle' (curious/thinking), 'ghost' (summon playful ghost companion), "
            "'ghost_nervous' (nervous/awkward/confused), 'sad' (sad/worried), 'pleading' (hopeful/puppy eyes), "
            "'pouting' (sulky/teased), 'angry' (annoyed/mock-scolding), 'shadow' (serious/dramatic forehead shadow), "
            "'pupil_shrink' (shocked/surprised), 'eyeshine_off' (deadpan/blank stare), 'neutral' (reset to calm idle). "
            "For ONE mood across the reply, pass `expressions` (e.g. ['smile'] or ['ghost', 'wink']). "
            "For CHANGING emotions across sentences (e.g. shocked -> nervous -> smiling), pass `sequence` with "
            "one step per sentence in spoken order (optionally with a short `cue` phrase from that sentence) "
            "instead of cramming all emotions into one list."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expressions": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": LIVE2D_EXPRESSIONS,
                    },
                    "description": "One or more simultaneous Live2D expressions for a single mood beat.",
                },
                "duration": {
                    "type": "number",
                    "description": "Duration in seconds to hold a single expression beat (default 5.0, range 1.5 to 12.0).",
                    "default": 5.0,
                },
                "sequence": {
                    "type": "array",
                    "description": (
                        "Ordered list of per-sentence emotion beats to play sequentially as AURA speaks each sentence. "
                        "Use this whenever AURA transitions through multiple moods in one reply."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "expressions": {
                                "type": "array",
                                "items": {"type": "string", "enum": LIVE2D_EXPRESSIONS},
                                "description": "1-2 expressions to show during this sentence.",
                            },
                            "duration": {
                                "type": "number",
                                "description": "Seconds to hold this beat (default 4.0).",
                                "default": 4.0,
                            },
                            "cue": {
                                "type": "string",
                                "description": "Optional short keyword/phrase from the sentence where this emotion should trigger.",
                            },
                        },
                        "required": ["expressions"],
                    },
                },
            },
        },
    },
}


def normalize_expressions(raw: Any) -> list[str]:
    """Normalize arbitrary expression names/aliases to valid Live2D expression keys."""
    if raw is None:
        return []
    items = [raw] if isinstance(raw, str) else list(raw) if isinstance(raw, (list, tuple)) else []
    normalized: list[str] = []
    for item in items:
        key = str(item or "").strip().lower()
        if not key:
            continue
        mapped = _EXPRESSION_ALIASES.get(key) or _EXPRESSION_ALIASES.get(key.replace("-", "_"))
        if mapped and mapped not in normalized:
            normalized.append(mapped)
    return normalized


def _normalize_step(step_dict: dict[str, Any], default_duration: float = 4.5) -> dict[str, Any]:
    raw_exprs = (
        step_dict.get("expressions")
        or step_dict.get("actions")
        or step_dict.get("emotion")
        or step_dict.get("expression")
    )
    expressions = normalize_expressions(raw_exprs) or ["smile"]

    raw_dur = step_dict.get("duration", step_dict.get("duration_sec", default_duration))
    try:
        duration = max(1.5, min(12.0, float(raw_dur)))
    except Exception:
        duration = default_duration

    if "neutral" in expressions:
        expressions = ["neutral"]
        duration = 0.0

    cue = str(step_dict.get("cue") or "").strip()
    return {
        "expressions": expressions,
        "duration": duration,
        "cue": cue,
    }


def execute_avatar_expression_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize single or sequential `set_avatar_expression` LLM tool calls."""
    raw_seq = arguments.get("sequence") or arguments.get("beats")
    steps: list[dict[str, Any]] = []

    if isinstance(raw_seq, list) and raw_seq:
        for item in raw_seq:
            if isinstance(item, dict):
                steps.append(_normalize_step(item, default_duration=4.0))
            elif isinstance(item, str):
                steps.append(_normalize_step({"expressions": [item]}, default_duration=4.0))

    if not steps:
        steps.append(_normalize_step(arguments, default_duration=5.0))

    first = steps[0]
    summary_parts = [
        f"Sentence {idx + 1}: {'+'.join(s['expressions'])} ({s['duration']:.1f}s)"
        for idx, s in enumerate(steps)
    ]
    if len(steps) > 1:
        guidance = (
            f"Live2D expression sequence queued ({len(steps)} steps, 1 per sentence in order): "
            f"{' -> '.join(summary_parts)}. "
            f"Now speak {len(steps)} clear sentences in this EXACT order starting from Sentence 1 "
            "(do NOT add an unmapped intro sentence before Sentence 1) so each sentence triggers its matching expression."
        )
    else:
        guidance = f"Live2D expression queued: {summary_parts[0]}. Now speak your reply naturally."

    return {
        "ok": True,
        "expressions": first["expressions"],
        "primary": first["expressions"][0],
        "duration": first["duration"],
        "steps": steps,
        "summary": guidance,
    }
