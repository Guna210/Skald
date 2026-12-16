"""Sample preview sentences and speech-rate calibration math (SPEC C1.4)."""

from __future__ import annotations

import math

from skald_core.rpc.server import INVALID_PARAMS, SkaldError
from skald_core.text.normalize import normalize

# Covers every language supported by FakeAdapter and KokoroAdapter.
PREVIEW_SAMPLES: dict[str, str] = {
    "en": (
        "A quiet lamp burned beside the open ledger on the wooden table "
        "while rain tapped softly against the glass."
    ),
    "en-us": (
        "The morning train rolled past the quiet harbor, carrying fresh letters "
        "and warm bread to the coastal town."
    ),
    "en-gb": (
        "Afternoon light drifted across the stone courtyard while the old clock "
        "chimed four from the library tower."
    ),
    "es": (
        "La luz de la tarde entraba por la ventana mientras las hojas del viejo "
        "libro descansaban sobre la mesa."
    ),
    "fr": (
        "La lumière du matin traversait le jardin tranquille tandis que le vent "
        "faisait doucement chanter les feuilles."
    ),
    "de": (
        "Am späten Nachmittag zog ein leichter Regen über die Dächer, während "
        "im Zimmer noch die alte Lampe brannte."
    ),
    "it": (
        "La luce del mattino illuminava la piazza silenziosa mentre il vento "
        "leggero muoveva le tende della finestra."
    ),
    "pt-br": (
        "A brisa da manhã atravessava o quintal silencioso enquanto a chuva fina "
        "caía devagar sobre os telhados."
    ),
    "ja": "静かな朝の光が窓から差し込み、机の上に置かれた古い本をやさしく照らしていました。",
    "zh": "清晨的微光穿过安静的窗棂，轻轻落在木桌上那本翻开的旧书页上。",
    "hi": ("सुबह की हल्की धूप शांत आँगन में फैली थी और मेज़ पर रखी पुरानी किताब के पन्ने हवा में धीरे हिल रहे थे।"),
}


def get_preview_sample(language: str) -> tuple[str, str]:
    """Return ``(canonical_language, sample_text)`` or raise ``INVALID_PARAMS`` if unknown."""
    norm = language.strip().lower()
    sample = PREVIEW_SAMPLES.get(norm)
    if sample is None:
        raise SkaldError(
            "internal",
            "Invalid params",
            details=[
                {
                    "loc": ["language"],
                    "msg": f"Unsupported preview language: {language!r}",
                    "type": "value_error",
                }
            ],
            hint=f"Supported preview languages: {', '.join(sorted(PREVIEW_SAMPLES))}.",
            code=INVALID_PARAMS,
        )
    return norm, sample


def count_calibration_chars(text: str) -> int:
    """Count calibration characters using C1.2 ``normalize()``.

    Counts every Unicode code point in the C1.2-normalized string (letters,
    digits, punctuation, and collapsed single ASCII spaces between words),
    while excluding leading/trailing whitespace, extra collapsed spaces, and
    C1.2-stripped invisible characters (``U+00AD``, ``U+200B``, ``U+2060``,
    ``U+FEFF``). This matches the character count used for chunk sizing and C1.4
    duration expectations.
    """
    return len(normalize(text))


def compute_chars_per_second(sample_text: str, duration_s: float) -> float:
    """Compute calibrated chars/s as ``count_calibration_chars(sample_text) / duration_s``."""
    char_count = count_calibration_chars(sample_text)
    if char_count <= 0:
        raise ValueError("sample_text must contain at least one countable character.")
    if isinstance(duration_s, bool) or not math.isfinite(duration_s) or duration_s <= 0.0:
        raise ValueError(f"duration_s must be finite and > 0, got {duration_s!r}")
    return float(char_count) / float(duration_s)
