#!/usr/bin/env python3
"""Spike T03.9 step 2: measure misaki English G2P without espeak fallback on PG EPUBs."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import onnxruntime as rt
from misaki import en

from skald_core.book import load_epub_book
from skald_core.text import normalize

REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = REPO_ROOT / ".cache" / "spike-kokoro-g2p"
MODELS_DIR = CACHE_DIR / "models"
OUT_PATH = Path(__file__).resolve().parent / "results" / "02_english_no_fallback.json"

BOOKS = [
    ("pg43-jekyll-hyde", REPO_ROOT / "core/tests/data/public_domain/pg43-jekyll-hyde.epub"),
    ("pg46-christmas-carol", REPO_ROOT / "core/tests/data/public_domain/pg46-christmas-carol.epub"),
]

SAMPLE_SENTENCE = "Mr. Utterson met Mr. Scrooge and Fezziwig at Lanyon's house."


def load_vocab(model_path: Path) -> dict[str, int]:
    sess = rt.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    meta = sess.get_modelmeta().custom_metadata_map
    raw = meta.get("kokoro_config") or meta["config"]
    return json.loads(raw)["vocab"]


def has_alpha(text: str) -> bool:
    return any(ch.isalpha() for ch in text)


def analyze_book(
    book_id: str,
    epub_path: Path,
    g2p_us: en.G2P,
    g2p_gb: en.G2P,
    vocab: dict[str, int],
) -> dict[str, object]:
    book = load_epub_book(epub_path)
    included_chapters = [ch for ch in book.chapters if ch.included]
    paragraphs = [normalize(p.text) for ch in included_chapters for p in ch.paragraphs]
    paragraphs = [p for p in paragraphs if p]

    per_accent: dict[str, dict[str, object]] = {}
    for accent, g2p in [("en-us", g2p_us), ("en-gb", g2p_gb)]:
        total_tokens = 0
        total_alpha_tokens = 0
        total_regex_words = 0
        ood_occurrences = 0
        ood_non_alpha = 0
        paragraphs_with_ood = 0
        ood_surface_counts: Counter[str] = Counter()
        ood_lower_counts: Counter[str] = Counter()
        ood_examples: dict[str, dict[str, object]] = {}
        non_vocab_chars: Counter[str] = Counter()

        for p_idx, para in enumerate(paragraphs):
            total_regex_words += len(re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", para))
            phonemes, tokens = g2p(para)
            para_had_ood = False

            for ch_p in phonemes:
                if ch_p not in vocab:
                    non_vocab_chars[ch_p] += 1

            for tk in tokens:
                total_tokens += 1
                is_alpha = has_alpha(tk.text)
                if is_alpha:
                    total_alpha_tokens += 1

                is_ood = tk.phonemes is None or "❓" in tk.phonemes
                if is_ood:
                    if is_alpha:
                        ood_occurrences += 1
                        para_had_ood = True
                        ood_surface_counts[tk.text] += 1
                        ood_lower_counts[tk.text.lower()] += 1
                        if tk.text not in ood_examples:
                            # Short snippet around the word
                            pos = para.find(tk.text)
                            start = max(0, pos - 30)
                            end = min(len(para), (pos if pos >= 0 else 0) + len(tk.text) + 30)
                            snippet = para[start:end].replace("\n", " ")
                            ood_examples[tk.text] = {
                                "word": tk.text,
                                "tag": tk.tag,
                                "raw_phonemes": tk.phonemes,
                                "emitted_in_str": "❓" if tk.phonemes is None else tk.phonemes,
                                "rating": tk._.rating,
                                "context": snippet,
                            }
                    else:
                        ood_non_alpha += 1

            if para_had_ood:
                paragraphs_with_ood += 1

        top_ood = []
        for word, count in ood_surface_counts.most_common(50):
            info = dict(ood_examples[word])
            info["count"] = count
            top_ood.append(info)

        unique_words_sorted = sorted(
            ood_surface_counts.keys(), key=lambda w: (-ood_surface_counts[w], w.lower(), w)
        )

        per_accent[accent] = {
            "total_tokens": total_tokens,
            "total_alpha_tokens": total_alpha_tokens,
            "total_regex_words": total_regex_words,
            "ood_word_occurrences": ood_occurrences,
            "ood_unique_surface": len(ood_surface_counts),
            "ood_unique_lower": len(ood_lower_counts),
            "ood_rate_pct_of_alpha_tokens": round(
                100.0 * ood_occurrences / max(1, total_alpha_tokens), 3
            ),
            "ood_non_alpha_tokens": ood_non_alpha,
            "paragraphs_with_ood": paragraphs_with_ood,
            "paragraphs_with_ood_pct": round(
                100.0 * paragraphs_with_ood / max(1, len(paragraphs)), 2
            ),
            "non_vocab_chars": dict(non_vocab_chars.most_common()),
            "top_50_ood": top_ood,
            "all_unique_ood": [
                {
                    "word": w,
                    "count": ood_surface_counts[w],
                    "tag": ood_examples[w]["tag"],
                    "emitted_in_str": ood_examples[w]["emitted_in_str"],
                    "context": ood_examples[w]["context"],
                }
                for w in unique_words_sorted
            ],
        }

    return {
        "book_id": book_id,
        "title": book.title,
        "total_chapters": len(book.chapters),
        "included_chapters": len(included_chapters),
        "included_paragraphs": len(paragraphs),
        "total_chars": sum(len(p) for p in paragraphs),
        "accents": per_accent,
    }


def run_drop_demo(g2p_us: en.G2P, vocab: dict[str, int]) -> dict[str, object]:
    model_path = MODELS_DIR / "kokoro-v1.0.onnx"
    voices_path = MODELS_DIR / "voices-v1.0.bin"
    if not model_path.exists() or not voices_path.exists():
        return {"skipped": "models not downloaded yet; run 01_inspect_packages_and_models.py first"}

    phonemes_no_fb, tokens_no_fb = g2p_us(SAMPLE_SENTENCE)
    ids_no_fb = [vocab[c] for c in phonemes_no_fb if c in vocab]

    sess = rt.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    voices = np.load(str(voices_path), allow_pickle=False)
    voice_arr = voices["af_heart"]

    def synth_duration(token_ids: list[int]) -> float:
        style = voice_arr[min(len(token_ids), len(voice_arr)) - 1]
        out = sess.run(
            None,
            {
                "input_ids": np.array([[0, *token_ids, 0]], dtype=np.int64),
                "style": np.asarray(style, dtype=np.float32),
                "speed": np.array([1.0], dtype=np.float32),
            },
        )
        return round(len(np.asarray(out[0]).ravel()) / 24000.0, 3)

    dur_no_fb = synth_duration(ids_no_fb)

    # Compare with espeak fallback via venv-full subprocess
    venv_full_py = CACHE_DIR / "venv-full" / "bin" / "python"
    espeak_phonemes = None
    ids_espeak = None
    dur_espeak = None
    if venv_full_py.exists():
        code = (
            "import json; from misaki import en, espeak; "
            "fb = espeak.EspeakFallback(british=False); "
            "g = en.G2P(trf=False, british=False, fallback=fb); "
            f"ps, _ = g({SAMPLE_SENTENCE!r}); print(json.dumps(ps))"
        )
        res = subprocess.run([str(venv_full_py), "-c", code], capture_output=True, text=True, check=True)
        espeak_phonemes = json.loads(res.stdout)
        ids_espeak = [vocab[c] for c in espeak_phonemes if c in vocab]
        dur_espeak = synth_duration(ids_espeak)

    return {
        "sentence": SAMPLE_SENTENCE,
        "unk_char": g2p_us.unk,
        "unk_in_kokoro_vocab": g2p_us.unk in vocab,
        "no_fallback_phonemes": phonemes_no_fb,
        "no_fallback_token_count": len(ids_no_fb),
        "no_fallback_audio_s": dur_no_fb,
        "no_fallback_tokens": [
            {"text": tk.text, "phonemes": tk.phonemes, "rating": tk._.rating} for tk in tokens_no_fb
        ],
        "espeak_fallback_phonemes": espeak_phonemes,
        "espeak_fallback_token_count": len(ids_espeak) if ids_espeak is not None else None,
        "espeak_fallback_audio_s": dur_espeak,
    }


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    assert "espeakng_loader" not in sys.modules
    assert "phonemizer" not in sys.modules

    vocab = load_vocab(MODELS_DIR / "kokoro-v1.0.onnx")
    g2p_us = en.G2P(trf=False, british=False, fallback=None)
    g2p_gb = en.G2P(trf=False, british=True, fallback=None)

    books_out = [analyze_book(bid, path, g2p_us, g2p_gb, vocab) for bid, path in BOOKS]

    # Combined unique OOD words across both books per accent (used by scripts 03 & 04)
    combined_ood: dict[str, list[dict[str, object]]] = {}
    for accent in ("en-us", "en-gb"):
        merged: Counter[str] = Counter()
        meta: dict[str, dict[str, object]] = {}
        for b in books_out:
            for item in b["accents"][accent]["all_unique_ood"]:  # type: ignore[index]
                w = item["word"]
                merged[w] += item["count"]
                if w not in meta:
                    meta[w] = {"word": w, "tag": item["tag"], "context": item["context"]}
        combined_ood[accent] = [
            {**meta[w], "total_count": c}
            for w, c in sorted(merged.items(), key=lambda kv: (-kv[1], kv[0].lower(), kv[0]))
        ]

    result = {
        "misaki_version": sys.modules["misaki"].__version__,
        "spacy_model": "en_core_web_sm",
        "gpl_modules_in_sys_modules": [
            m for m in sys.modules if "espeak" in m or "phonemizer" in m
        ],
        "books": books_out,
        "combined_unique_ood": combined_ood,
        "drop_demonstration": run_drop_demo(g2p_us, vocab),
    }

    OUT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    for b in books_out:
        for acc, stats in b["accents"].items():  # type: ignore[union-attr]
            print(
                f"  {b['book_id']} [{acc}]: "
                f"{stats['ood_word_occurrences']}/{stats['total_alpha_tokens']} "
                f"({stats['ood_rate_pct_of_alpha_tokens']}%), "
                f"unique surface={stats['ood_unique_surface']}, "
                f"unique lower={stats['ood_unique_lower']}, "
                f"paras w/ OOD={stats['paragraphs_with_ood']}/{b['included_paragraphs']} "
                f"({stats['paragraphs_with_ood_pct']}%)"
            )


if __name__ == "__main__":
    main()
