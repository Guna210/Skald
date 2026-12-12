#!/usr/bin/env python3
"""Spike T03.9 step 3: evaluate espeak-ng 1.52.0 as a separate executable via subprocess."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

from misaki import espeak as misaki_espeak
from skald_core.book import load_epub_book
from skald_core.text import normalize

REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = REPO_ROOT / ".cache" / "spike-kokoro-g2p"
ESPEAK_DIR = CACHE_DIR / "espeak-ng"
RELOCATED_DIR = ESPEAK_DIR / "relocated"
ESPEAK_BIN = RELOCATED_DIR / "espeak-ng"
IN_02_PATH = Path(__file__).resolve().parent / "results" / "02_english_no_fallback.json"
OUT_PATH = Path(__file__).resolve().parent / "results" / "03_espeak_subprocess.json"

ESPEAK_MSI_URL = "https://github.com/espeak-ng/espeak-ng/releases/download/1.52.0/espeak-ng.msi"
ESPEAK_SRC_URL = "https://github.com/espeak-ng/espeak-ng/archive/refs/tags/1.52.0.tar.gz"

E2M = misaki_espeak.EspeakFallback.E2M

# Non-English sentences from kokoro-onnx/examples + multi-clause punctuation test
NON_EN_TESTS = {
    "es": [
        "No cuentes los días, haz que los días cuenten.",
        "¿Cómo estás? ¡Qué día tan bueno, amigo!",
    ],
    "fr-fr": [
        "On ne voit bien qu’avec le cœur. L’essentiel est invisible pour les yeux.",
        "Bonjour ! Comment allez-vous, monsieur ?",
    ],
    "hi": [
        "सपने वो नहीं जो हम सोते समय देखते हैं, सपने वो हैं जो हमें सोने नहीं देते।",
        "नमस्ते! आप कैसे हैं?",
    ],
    "it": [
        "Non sognare la tua vita, vivi il tuo sogno.",
        "Buongiorno! Come stai, amico mio?",
    ],
    "pt-br": [
        "Não sonhe sua vida, viva seu sonho.",
        "Olá! Tudo bem com você, meu amigo?",
    ],
}

# Punctuation splitter to mirror phonemizer's preserve_punctuation=True without GPL code
# Keep apostrophes (' / ’) inside words so French "qu’avec"/"L’essentiel" stay intact.
_PUNCT_SPLIT_RE = re.compile(r"([,;:.!?¡¿।…—–\"«»()\[\]{}“”]+)")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_if_missing(url: str, dest: Path) -> None:
    if dest.exists():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "Skald-Spike/0.1"})
    with urllib.request.urlopen(req, timeout=120) as resp, part.open("wb") as out:
        while chunk := resp.read(1024 * 1024):
            out.write(chunk)
    os.replace(part, dest)


def ensure_espeak_built() -> dict[str, object]:
    ESPEAK_DIR.mkdir(parents=True, exist_ok=True)
    msi_path = ESPEAK_DIR / "espeak-ng.msi"
    src_tgz = ESPEAK_DIR / "espeak-ng-1.52.0.tar.gz"
    download_if_missing(ESPEAK_MSI_URL, msi_path)
    download_if_missing(ESPEAK_SRC_URL, src_tgz)

    src_dir = ESPEAK_DIR / "src"
    if not (src_dir / "CMakeLists.txt").exists():
        shutil.rmtree(src_dir, ignore_errors=True)
        src_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["tar", "-xzf", str(src_tgz), "-C", str(src_dir), "--strip-components=1"],
            check=True,
        )

    if not ESPEAK_BIN.exists():
        build_dir = ESPEAK_DIR / "build"
        install_dir = ESPEAK_DIR / "install"
        shutil.rmtree(build_dir, ignore_errors=True)
        shutil.rmtree(install_dir, ignore_errors=True)
        subprocess.run(
            [
                "cmake",
                "-S",
                str(src_dir),
                "-B",
                str(build_dir),
                "-DCMAKE_BUILD_TYPE=Release",
                f"-DCMAKE_INSTALL_PREFIX={install_dir}",
                "-DBUILD_SHARED_LIBS=OFF",
                "-DUSE_ASYNC=OFF",
                "-DUSE_MBROLA=OFF",
                "-DUSE_LIBSONIC=OFF",
                "-DUSE_LIBPCAUDIO=OFF",
                "-DUSE_KLATT=OFF",
                "-DUSE_SPEECHPLAYER=OFF",
                "-DENABLE_TESTS=OFF",
            ],
            check=True,
        )
        subprocess.run(
            ["cmake", "--build", str(build_dir), f"-j{os.cpu_count() or 2}"],
            check=True,
        )
        subprocess.run(["cmake", "--install", str(build_dir)], check=True)
        RELOCATED_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(install_dir / "bin" / "espeak-ng", ESPEAK_BIN)
        subprocess.run(["strip", "--strip-all", str(ESPEAK_BIN)], check=True)
        data_dst = RELOCATED_DIR / "espeak-ng-data"
        shutil.rmtree(data_dst, ignore_errors=True)
        shutil.copytree(install_dir / "share" / "espeak-ng-data", data_dst)

    tar_xz = ESPEAK_DIR / "espeak-ng-1.52.0-linux64.tar.xz"
    if not tar_xz.exists():
        subprocess.run(
            ["tar", "-cJf", str(tar_xz), "-C", str(RELOCATED_DIR), "espeak-ng", "espeak-ng-data"],
            check=True,
        )

    ldd_res = subprocess.run(["ldd", str(ESPEAK_BIN)], capture_output=True, text=True, check=True)
    data_files = [f for f in (RELOCATED_DIR / "espeak-ng-data").rglob("*") if f.is_file()]
    data_bytes = sum(f.stat().st_size for f in data_files)

    # Check relocatability with --path= and ESPEAK_DATA_PATH
    r_path = subprocess.run(
        [str(ESPEAK_BIN), f"--path={RELOCATED_DIR}", "-v", "en-us", "-q", "--ipa=3", "--tie=^", "Utterson"],
        capture_output=True,
        text=True,
        check=True,
    )
    env = dict(os.environ)
    env["ESPEAK_DATA_PATH"] = str(RELOCATED_DIR)
    r_env = subprocess.run(
        [str(ESPEAK_BIN), "-v", "en-us", "-q", "--ipa=3", "--tie=^", "Utterson"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )

    return {
        "msi": {
            "url": ESPEAK_MSI_URL,
            "size_bytes": msi_path.stat().st_size,
            "sha256": sha256_file(msi_path),
        },
        "source_tarball": {
            "url": ESPEAK_SRC_URL,
            "size_bytes": src_tgz.stat().st_size,
            "sha256": sha256_file(src_tgz),
        },
        "linux_build": {
            "binary_stripped_bytes": ESPEAK_BIN.stat().st_size,
            "data_dir_bytes": data_bytes,
            "data_file_count": len(data_files),
            "tar_xz_bytes": tar_xz.stat().st_size,
            "tar_xz_sha256": sha256_file(tar_xz),
            "ldd": [ln.strip() for ln in ldd_res.stdout.splitlines() if ln.strip()],
            "relocated_via_flag_out": r_path.stdout.strip(),
            "relocated_via_env_out": r_env.stdout.strip(),
        },
    }


def run_espeak_cli(text: str, lang: str) -> str:
    # Replace [[ / ]] so espeak does not interpret literal brackets as phoneme input,
    # and always terminate with \n (espeak-ng --stdin drops final byte without trailing \n).
    safe = text.replace("[[", "[").replace("]]", "]")
    if not safe.endswith("\n"):
        safe += "\n"
    res = subprocess.run(
        [str(ESPEAK_BIN), f"--path={RELOCATED_DIR}", "-v", lang, "-q", "--ipa=3", "--tie=^", "--stdin"],
        input=safe,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return " ".join(ln.strip() for ln in res.stdout.splitlines() if ln.strip())


def apply_e2m_fallback(ps: str, british: bool) -> str:
    for old, new in E2M:
        ps = ps.replace(old, new)
    ps = re.sub(r"(\S)\u0329", r"ᵊ\1", ps).replace(chr(809), "")
    if british:
        ps = ps.replace("e^ə", "ɛː")
        ps = ps.replace("iə", "ɪə")
        ps = ps.replace("ə^ʊ", "Q")
    else:
        ps = ps.replace("o^ʊ", "O")
        ps = ps.replace("ɜːɹ", "ɜɹ")
        ps = ps.replace("ɜː", "ɜɹ")
        ps = ps.replace("ɪə", "iə")
        ps = ps.replace("ː", "")
    ps = ps.replace("o", "ɔ")
    ps = ps.replace("ɾ", "T").replace("ʔ", "t")
    return ps.replace("^", "")


def apply_espeak_g2p_post(ps: str) -> str:
    e2m = sorted({
        "a^ɪ": "I",
        "a^ʊ": "W",
        "d^z": "ʣ",
        "d^ʒ": "ʤ",
        "e^ɪ": "A",
        "o^ʊ": "O",
        "ə^ʊ": "Q",
        "s^s": "S",
        "t^s": "ʦ",
        "t^ʃ": "ʧ",
        "ɔ^ɪ": "Y",
    }.items())
    for old, new in e2m:
        ps = ps.replace(old, new)
    ps = ps.replace("^", "").replace("-", "")
    return ps


def run_espeak_sentence_preserve_punct(text: str, lang: str) -> str:
    # Split on punctuation, phonemize text spans, preserve punctuation tokens.
    parts = _PUNCT_SPLIT_RE.split(text)
    text_spans = [p for idx, p in enumerate(parts) if idx % 2 == 0 and p.strip()]
    if not text_spans:
        return text
    # Join spans with '\n' using a sentence break marker '.' only if safe? No: separate call or clean join.
    # For parity test, call per-span or batch; measure per-sentence directly too.
    out_parts: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out_parts.append(part)
        elif part.strip():
            # Strip language switch tags like (en)...(es) if any, matching phonemizer language_switch='remove-flags'
            raw = run_espeak_cli(part, lang)
            raw = re.sub(r"\([a-z]{2,3}(?:-[a-z]{2,4})?\)", "", raw)
            lead = " " if part[0].isspace() else ""
            trail = " " if part[-1].isspace() else ""
            out_parts.append(lead + apply_espeak_g2p_post(raw) + trail)
        elif part:
            out_parts.append(" ")
    return re.sub(r"\s+", " ", "".join(out_parts)).strip()


def pct_stats(values_ms: list[float]) -> dict[str, float]:
    s = sorted(values_ms)
    n = len(s)
    return {
        "n": n,
        "mean_ms": round(statistics.mean(s), 3),
        "median_ms": round(statistics.median(s), 3),
        "p95_ms": round(s[min(n - 1, int(0.95 * n))], 3),
        "min_ms": round(s[0], 3),
        "max_ms": round(s[-1], 3),
    }


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    artifacts = ensure_espeak_built()

    data_02 = json.loads(IN_02_PATH.read_text(encoding="utf-8"))

    # 1. Parity comparison on all unique OOD words (en-us & en-gb)
    parity_en: dict[str, object] = {}
    for accent, british in [("en-us", False), ("en-gb", True)]:
        fb_inproc = misaki_espeak.EspeakFallback(british=british)
        words = [item["word"] for item in data_02["combined_unique_ood"][accent]]
        exact = 0
        pure_alpha_total = 0
        pure_alpha_exact = 0
        diffs = []
        for w in words:
            is_pure_alpha = w.replace("’", "").replace("'", "").isalpha()
            if is_pure_alpha:
                pure_alpha_total += 1
            inproc_ps, _ = fb_inproc(type("Tok", (), {"text": w})())
            sub_raw = run_espeak_cli(w, accent)
            sub_ps = apply_e2m_fallback(sub_raw, british=british)
            if inproc_ps == sub_ps:
                exact += 1
                if is_pure_alpha:
                    pure_alpha_exact += 1
            else:
                diffs.append({"word": w, "inproc": inproc_ps, "subprocess": sub_ps, "raw_cli": sub_raw})
        parity_en[accent] = {
            "total_unique_ood": len(words),
            "exact_matches": exact,
            "match_pct": round(100.0 * exact / max(1, len(words)), 2),
            "pure_alpha_total": pure_alpha_total,
            "pure_alpha_exact_matches": pure_alpha_exact,
            "pure_alpha_match_pct": round(100.0 * pure_alpha_exact / max(1, pure_alpha_total), 2),
            "diffs": diffs,
            "total_diffs": len(diffs),
        }

    # 2. Parity comparison on non-English languages
    parity_non_en: dict[str, list[dict[str, str]]] = {}
    for lang, sents in NON_EN_TESTS.items():
        g2p = misaki_espeak.EspeakG2P(language=lang)
        rows = []
        for s in sents:
            inproc_ps, _ = g2p(s)
            raw_cli = apply_espeak_g2p_post(run_espeak_cli(s, lang))
            split_cli = run_espeak_sentence_preserve_punct(s, lang)
            rows.append({
                "text": s,
                "misaki_inproc": inproc_ps,
                "cli_raw": raw_cli,
                "cli_punct_split": split_cli,
                "punct_split_exact_match": str(inproc_ps == split_cli),
            })
        parity_non_en[lang] = rows

    # 3. Edge cases: brackets, stdin trailing-newline truncation
    bracket_safe = run_espeak_cli("[[h@lO]]".replace("[[", "[").replace("]]", "]"), "en-us")
    stdin_no_nl = subprocess.run(
        [str(ESPEAK_BIN), f"--path={RELOCATED_DIR}", "-v", "en-us", "-q", "--ipa=3", "--tie=^", "--stdin"],
        input="Hyde",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout.strip()
    stdin_with_nl = run_espeak_cli("Hyde", "en-us")

    # 4. Latency benchmarks
    # Warmup
    for _ in range(3):
        run_espeak_cli("Utterson", "en-us")

    ood_words_100 = [item["word"] for item in data_02["combined_unique_ood"]["en-us"][:100]]
    per_word_ms = []
    for w in ood_words_100:
        t0 = time.perf_counter()
        run_espeak_cli(w, "en-us")
        per_word_ms.append((time.perf_counter() - t0) * 1000.0)

    # Extract 50 real sentences from pg43
    book43 = load_epub_book(REPO_ROOT / "core/tests/data/public_domain/pg43-jekyll-hyde.epub")
    sents_50: list[str] = []
    for ch in book43.chapters:
        if not ch.included:
            continue
        for p in ch.paragraphs:
            txt = normalize(p.text)
            if 40 <= len(txt) <= 220:
                sents_50.append(txt)
            if len(sents_50) >= 50:
                break
        if len(sents_50) >= 50:
            break

    per_sentence_ms = []
    for s in sents_50:
        t0 = time.perf_counter()
        run_espeak_cli(s, "en-us")
        per_sentence_ms.append((time.perf_counter() - t0) * 1000.0)

    # Batched stdin: 100 alpha-only words separated by ".\n" in ONE subprocess call
    alpha_100 = [re.sub(r"[^A-Za-z]", "", w) or "word" for w in ood_words_100]
    batched_input = ".\n".join(alpha_100) + ".\n"
    batch_times_ms = []
    batch_lines_out = 0
    for _ in range(5):
        t0 = time.perf_counter()
        r = subprocess.run(
            [str(ESPEAK_BIN), f"--path={RELOCATED_DIR}", "-v", "en-us", "-q", "--ipa=3", "--tie=^", "--stdin"],
            input=batched_input,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        batch_times_ms.append((time.perf_counter() - t0) * 1000.0)
        batch_lines_out = len([ln for ln in r.stdout.splitlines() if ln.strip()])

    # Compute projected book overheads
    mean_word_ms = statistics.mean(per_word_ms)
    mean_sent_ms = statistics.mean(per_sentence_ms)
    proj = {
        "pg43_uncached_543_words_s": round(543 * mean_word_ms / 1000.0, 3),
        "pg43_cached_70_unique_words_s": round(70 * mean_word_ms / 1000.0, 3),
        "pg46_uncached_312_words_s": round(312 * mean_word_ms / 1000.0, 3),
        "pg46_cached_86_unique_words_s": round(86 * mean_word_ms / 1000.0, 3),
        "french_500_sentences_s": round(500 * mean_sent_ms / 1000.0, 3),
    }

    result = {
        "artifacts": artifacts,
        "parity_english_ood": parity_en,
        "parity_non_english": parity_non_en,
        "edge_cases": {
            "raw_brackets_cli": subprocess.run(
                [str(ESPEAK_BIN), f"--path={RELOCATED_DIR}", "-v", "en-us", "-q", "--ipa=3", "--tie=^", "[[h@lO]]"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip(),
            "escaped_brackets_cli": bracket_safe,
            "stdin_without_trailing_newline_Hyde": stdin_no_nl,
            "stdin_with_trailing_newline_Hyde": stdin_with_nl,
            "note_bracket_injection": "Raw espeak-ng interprets [[...]] as phoneme literals unless escaped.",
            "note_stdin_newline": "espeak-ng --stdin truncates the last byte unless input ends with '\\n'.",
        },
        "latency": {
            "per_word_spawn": pct_stats(per_word_ms),
            "per_sentence_spawn": pct_stats(per_sentence_ms),
            "batched_100_words_single_spawn": {
                "runs": 5,
                "mean_total_ms": round(statistics.mean(batch_times_ms), 3),
                "amortized_ms_per_word": round(statistics.mean(batch_times_ms) / 100.0, 4),
                "output_lines": batch_lines_out,
            },
            "book_projections": proj,
        },
    }

    OUT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    print("Parity en-us:", parity_en["en-us"]["exact_matches"], "/", parity_en["en-us"]["total_unique_ood"])
    print("Parity en-gb:", parity_en["en-gb"]["exact_matches"], "/", parity_en["en-gb"]["total_unique_ood"])
    print("Latency per-word:", result["latency"]["per_word_spawn"])
    print("Latency per-sentence:", result["latency"]["per_sentence_spawn"])
    print("Latency batched 100 words:", result["latency"]["batched_100_words_single_spawn"])


if __name__ == "__main__":
    main()
