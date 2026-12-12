#!/usr/bin/env python3
"""Spike T03.9 step 4: evaluate permissive fallbacks on OOD words from step 2."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime as rt

REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = REPO_ROOT / ".cache" / "spike-kokoro-g2p"
PERM_DIR = CACHE_DIR / "permissive"
ONNX_G2P_DIR = PERM_DIR / "g2p-en-us-onnx"
MODELS_DIR = CACHE_DIR / "models"
IN_02_PATH = Path(__file__).resolve().parent / "results" / "02_english_no_fallback.json"
IN_03_PATH = Path(__file__).resolve().parent / "results" / "03_espeak_subprocess.json"
OUT_PATH = Path(__file__).resolve().parent / "results" / "04_permissive_fallbacks.json"

INFERENCE4J_REV = "d37c4eab8017666e63bb417350544fa6b4193af4"
INFERENCE4J_BASE = f"https://huggingface.co/inference4j/g2p-en-us/resolve/{INFERENCE4J_REV}"
CMU_URL = f"{INFERENCE4J_BASE}/cmu_misaki_us.json"
BART_FILES = ["config.json", "encoder_model.onnx", "decoder_model.onnx", "decoder_with_past_model.onnx"]

UPSTREAM_SAFETENSORS = {
    "en_us": "https://huggingface.co/PeterReid/graphemes_to_phonemes_en_us/resolve/a5631b285d18d59483c32c0c3379cb9fac924f4b/model.safetensors",
    "en_gb": "https://huggingface.co/PeterReid/graphemes_to_phonemes_en_gb/resolve/d8357d5067fa26a5c34134d6bbcf4bbf000c0ac8/model.safetensors",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_if_missing(url: str, dest: Path) -> dict[str, object]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        part = dest.with_suffix(dest.suffix + ".part")
        req = urllib.request.Request(url, headers={"User-Agent": "Skald-Spike/0.1"})
        with urllib.request.urlopen(req, timeout=120) as resp, part.open("wb") as out:
            while chunk := resp.read(1024 * 1024):
                out.write(chunk)
        os.replace(part, dest)
    return {
        "file": dest.name,
        "url": url,
        "size_bytes": dest.stat().st_size,
        "sha256": sha256_file(dest),
    }


def load_kokoro_vocab(model_path: Path) -> set[str]:
    sess = rt.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    meta = sess.get_modelmeta().custom_metadata_map
    raw = meta.get("kokoro_config") or meta["config"]
    return set(json.loads(raw)["vocab"].keys())


class OnnxBartG2P:
    """Pure onnxruntime + numpy greedy decoder for PeterReid BART G2P (exported by inference4j)."""

    def __init__(self, model_dir: Path) -> None:
        cfg = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        self.bos_id = int(cfg["bos_token_id"])
        self.eos_id = int(cfg["eos_token_id"])
        self.unk_id = int(cfg.get("unk_token_id", 3))
        self.max_len = int(cfg.get("max_position_embeddings", 64))
        # Preserve index positions; first 4 chars '____' are special tokens (pad/bos/eos/unk).
        self.grapheme_to_id = {
            ch: idx for idx, ch in enumerate(cfg["grapheme_chars"]) if idx >= 4
        }
        self.id_to_phoneme = {
            idx: ch for idx, ch in enumerate(cfg["phoneme_chars"]) if idx >= 4
        }
        self.enc = rt.InferenceSession(
            str(model_dir / "encoder_model.onnx"), providers=["CPUExecutionProvider"]
        )
        self.dec = rt.InferenceSession(
            str(model_dir / "decoder_model.onnx"), providers=["CPUExecutionProvider"]
        )

    def predict(self, word: str) -> str:
        enc_ids = [self.bos_id] + [self.grapheme_to_id.get(ch, self.unk_id) for ch in word] + [self.eos_id]
        enc_arr = np.array([enc_ids], dtype=np.int64)
        enc_mask = np.ones_like(enc_arr, dtype=np.int64)
        enc_hidden = self.enc.run(None, {"input_ids": enc_arr, "attention_mask": enc_mask})[0]

        dec_ids = [self.bos_id]
        for _ in range(self.max_len):
            logits = self.dec.run(
                None,
                {
                    "encoder_attention_mask": enc_mask,
                    "input_ids": np.array([dec_ids], dtype=np.int64),
                    "encoder_hidden_states": enc_hidden,
                },
            )[0]
            nxt = int(np.argmax(logits[0, -1]))
            if nxt == self.eos_id:
                break
            dec_ids.append(nxt)
        raw = "".join(self.id_to_phoneme.get(t, "") for t in dec_ids[1:] if t > 3)
        # Apply misaki/en.py v1.0 normalization (ɾ -> T, ʔ -> t)
        return raw.replace("ɾ", "T").replace("ʔ", "t")


def eval_ttstokenizer(words: list[str]) -> dict[str, object]:
    py_exe = CACHE_DIR / "venv-permissive" / "bin" / "python"
    empty_nltk = CACHE_DIR / "nltk_empty"
    empty_nltk.mkdir(parents=True, exist_ok=True)
    nltk_dir = CACHE_DIR / "nltk_data"
    nltk_dir.mkdir(parents=True, exist_ok=True)

    # 1. Probe offline import with empty NLTK_DATA and proxy/no-network simulation
    # Note: we do not mock sockets; instead check nltk.data.find failure before import downloads.
    offline_probe = subprocess.run(
        [
            str(py_exe),
            "-c",
            (
                "import nltk; "
                "nltk.data.path = [r'" + str(empty_nltk) + "']; "
                "nltk.data.find('taggers/averaged_perceptron_tagger.zip')"
            ),
        ],
        capture_output=True,
        text=True,
    )

    env = dict(os.environ)
    env["NLTK_DATA"] = str(nltk_dir)
    # Run IPATokenizer(tokenize=False) on words
    code = f"""
import json, time, statistics
from ttstokenizer import IPATokenizer
tok = IPATokenizer(tokenize=False, transcribe=True)
words = {json.dumps(words)}
# warmup
for w in words[:3]:
    tok(w)
out = {{}}
times = []
for w in words:
    t0 = time.perf_counter()
    res = tok(w)
    times.append((time.perf_counter() - t0) * 1000.0)
    out[w] = res
print(json.dumps({{
    'outputs': out,
    'mean_ms': round(statistics.mean(times), 3),
    'median_ms': round(statistics.median(times), 3),
    'p95_ms': round(sorted(times)[min(len(times)-1, int(0.95*len(times)))], 3),
}}))
"""
    res = subprocess.run([str(py_exe), "-c", code], env=env, capture_output=True, text=True, check=True)
    parsed = json.loads(res.stdout)

    site_pkg = CACHE_DIR / "venv-permissive" / "lib" / "python3.12" / "site-packages"
    pkg_bytes = sum(f.stat().st_size for f in site_pkg.rglob("*") if f.is_file())
    nltk_bytes = sum(f.stat().st_size for f in nltk_dir.rglob("*") if f.is_file())

    return {
        "offline_nltk_find_returncode": offline_probe.returncode,
        "offline_note": "import ttstokenizer calls nltk.download() at import time if taggers/cmudict are missing.",
        "venv_site_packages_bytes": pkg_bytes,
        "nltk_data_bytes": nltk_bytes,
        **parsed,
    }


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    cmu_meta = download_if_missing(CMU_URL, PERM_DIR / "cmu_misaki_us.json")
    bart_meta = [download_if_missing(f"{INFERENCE4J_BASE}/{f}", ONNX_G2P_DIR / f) for f in BART_FILES]

    # Check upstream safetensors HEAD size
    upstream_sizes = {}
    for k, url in UPSTREAM_SAFETENSORS.items():
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Skald-Spike/0.1"})
        with urllib.request.urlopen(req, timeout=20) as r:
            upstream_sizes[k] = {"url": url, "content_length": int(r.headers.get("Content-Length", 0))}

    cmu_dict: dict[str, object] = json.loads((PERM_DIR / "cmu_misaki_us.json").read_text(encoding="utf-8"))
    kokoro_vocab = load_kokoro_vocab(MODELS_DIR / "kokoro-v1.0.onnx")

    data_02 = json.loads(IN_02_PATH.read_text(encoding="utf-8"))
    data_03 = json.loads(IN_03_PATH.read_text(encoding="utf-8"))
    ood_items = data_02["combined_unique_ood"]["en-us"]
    ood_words = [x["word"] for x in ood_items]

    # Reference espeak-ng outputs via script 03's subprocess binary (or misaki.espeak in venv-full)
    # Use venv-full's misaki.espeak as the ground-truth baseline for Kokoro OOD
    venv_full_py = CACHE_DIR / "venv-full" / "bin" / "python"
    espeak_ref_res = subprocess.run(
        [
            str(venv_full_py),
            "-c",
            (
                "import json; from misaki import espeak; "
                "fb = espeak.EspeakFallback(british=False); "
                f"words = {json.dumps(ood_words)}; "
                "print(json.dumps({w: fb(type('T', (), {'text': w})())[0] for w in words}))"
            ),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    espeak_ref: dict[str, str] = json.loads(espeak_ref_res.stdout)

    # 1. CMUdict coverage on en-us OOD words
    cmu_hits_exact = 0
    cmu_hits_lower = 0
    cmu_occ_exact = 0
    cmu_occ_lower = 0
    total_occ = sum(x["total_count"] for x in ood_items)
    cmu_rescued = []
    cmu_missed = []
    for item in ood_items:
        w = item["word"]
        cnt = item["total_count"]
        if w in cmu_dict:
            cmu_hits_exact += 1
            cmu_occ_exact += cnt
        if w.lower() in cmu_dict or w in cmu_dict:
            cmu_hits_lower += 1
            cmu_occ_lower += cnt
            cmu_rescued.append(w)
        else:
            cmu_missed.append(w)

    # 2. ONNX BART G2P evaluation
    bart = OnnxBartG2P(ONNX_G2P_DIR)
    for w in ood_words[:3]:
        bart.predict(w)

    bart_out: dict[str, str] = {}
    bart_times: list[float] = []
    bart_valid_vocab = 0
    bart_exact_espeak = 0
    bart_sims: list[float] = []

    for w in ood_words:
        t0 = time.perf_counter()
        ps = bart.predict(w)
        bart_times.append((time.perf_counter() - t0) * 1000.0)
        bart_out[w] = ps
        if ps and all(ch in kokoro_vocab for ch in ps):
            bart_valid_vocab += 1
        ref = espeak_ref[w]
        if ps == ref:
            bart_exact_espeak += 1
        bart_sims.append(difflib.SequenceMatcher(None, ps, ref).ratio())

    # 3. ttstokenizer evaluation
    tts_eval = eval_ttstokenizer(ood_words)
    tts_valid_vocab = 0
    tts_nonvocab_chars: set[str] = set()
    for w, ps in tts_eval["outputs"].items():
        if ps and all(ch in kokoro_vocab for ch in ps):
            tts_valid_vocab += 1
        else:
            tts_nonvocab_chars.update(ch for ch in ps if ch not in kokoro_vocab)

    # 4. Top 30 side-by-side comparison
    top_30 = []
    for item in ood_items[:30]:
        w = item["word"]
        cmu_val = cmu_dict.get(w) or cmu_dict.get(w.lower())
        if isinstance(cmu_val, dict):
            cmu_val = cmu_val.get("DEFAULT")
        top_30.append({
            "word": w,
            "count": item["total_count"],
            "espeak_ref": espeak_ref[w],
            "cmu_misaki_us": cmu_val,
            "peterreid_bart_onnx": bart_out[w],
            "ttstokenizer_ipa": tts_eval["outputs"][w],
        })

    pypi_01 = json.loads(
        (Path(__file__).resolve().parent / "results" / "01_packages_and_models.json").read_text(encoding="utf-8")
    )["pypi"]

    other_candidates = {
        "g2p_en": {
            "version": pypi_01["g2p-en"]["version"],
            "package_license": pypi_01["g2p-en"]["license_field"],
            "disqualifier": f"Runtime dependency distance=={pypi_01['distance']['version']} is GPL (classifiers: {pypi_01['distance']['license_classifiers']}).",
        },
        "cmudict_pypi": {
            "version": pypi_01["cmudict"]["version"],
            "package_license": pypi_01["cmudict"]["license_field"],
            "disqualifier": "PyPI wrapper package is GPL-3.0-or-later even though upstream CMUdict data is BSD-2-Clause.",
        },
        "gruut": {
            "version": pypi_01["gruut"]["version"],
            "package_license": pypi_01["gruut"]["license_classifiers"],
            "disqualifier": "sdist-only on PyPI (no wheels), depends on LGPL num2words + Babel/dateparser/networkx, Wiktionary CC-BY-SA / CMUdict data, and IPA does not match Misaki tokens.",
        },
        "openphonemizer_and_deep_phonemizer": {
            "versions": [pypi_01["openphonemizer"]["version"], pypi_01["deep-phonemizer"]["version"]],
            "licenses": [pypi_01["openphonemizer"]["license_field"], pypi_01["deep-phonemizer"]["license_field"]],
            "disqualifier": "Requires PyTorch at runtime (conflicts with D6 PyTorch-free core); deep-phonemizer is sdist-only.",
        },
        "epitran": {
            "version": pypi_01["epitran"]["version"],
            "package_license": pypi_01["epitran"]["license_field"],
            "disqualifier": "No English lexical stress marks and standard IPA diverges from Kokoro/Misaki US/GB conventions.",
        },
    }

    sorted_times = sorted(bart_times)
    result = {
        "artifacts": {
            "cmu_misaki_us": cmu_meta,
            "inference4j_g2p_en_us_onnx": bart_meta,
            "peterreid_upstream_safetensors": upstream_sizes,
        },
        "cmu_misaki_us_eval": {
            "dict_entries": len(cmu_dict),
            "unique_ood_tested": len(ood_words),
            "unique_hits_exact": cmu_hits_exact,
            "unique_hits_lower_or_exact": cmu_hits_lower,
            "unique_hit_pct": round(100.0 * cmu_hits_lower / max(1, len(ood_words)), 2),
            "occurrence_hits_lower_or_exact": cmu_occ_lower,
            "occurrence_total": total_occ,
            "occurrence_hit_pct": round(100.0 * cmu_occ_lower / max(1, total_occ), 2),
            "rescued_examples": cmu_rescued[:20],
            "still_missed_top20": cmu_missed[:20],
        },
        "peterreid_bart_onnx_eval": {
            "total_onnx_bytes": sum(x["size_bytes"] for x in bart_meta if x["file"].endswith(".onnx")),
            "decoder_without_past_plus_encoder_bytes": sum(
                x["size_bytes"]
                for x in bart_meta
                if x["file"] in ("encoder_model.onnx", "decoder_model.onnx")
            ),
            "words_tested": len(ood_words),
            "valid_kokoro_vocab_count": bart_valid_vocab,
            "valid_kokoro_vocab_pct": round(100.0 * bart_valid_vocab / max(1, len(ood_words)), 2),
            "exact_match_espeak_count": bart_exact_espeak,
            "exact_match_espeak_pct": round(100.0 * bart_exact_espeak / max(1, len(ood_words)), 2),
            "mean_seq_similarity_vs_espeak": round(statistics.mean(bart_sims), 4),
            "latency_mean_ms": round(statistics.mean(bart_times), 3),
            "latency_median_ms": round(statistics.median(bart_times), 3),
            "latency_p95_ms": round(sorted_times[min(len(sorted_times) - 1, int(0.95 * len(sorted_times)))], 3),
        },
        "ttstokenizer_eval": {
            "offline_nltk_find_returncode": tts_eval["offline_nltk_find_returncode"],
            "offline_note": tts_eval["offline_note"],
            "venv_site_packages_bytes": tts_eval["venv_site_packages_bytes"],
            "nltk_data_bytes": tts_eval["nltk_data_bytes"],
            "words_tested": len(ood_words),
            "valid_kokoro_vocab_count": tts_valid_vocab,
            "valid_kokoro_vocab_pct": round(100.0 * tts_valid_vocab / max(1, len(ood_words)), 2),
            "non_kokoro_vocab_chars": sorted(tts_nonvocab_chars),
            "latency_mean_ms": tts_eval["mean_ms"],
            "latency_median_ms": tts_eval["median_ms"],
            "latency_p95_ms": tts_eval["p95_ms"],
        },
        "top_30_side_by_side": top_30,
        "other_candidates_audited": other_candidates,
    }

    OUT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    print("CMU hit:", result["cmu_misaki_us_eval"]["unique_hits_lower_or_exact"], "/", len(ood_words),
          f"({result['cmu_misaki_us_eval']['occurrence_hit_pct']}% of occurrences)")
    print("BART ONNX:", result["peterreid_bart_onnx_eval"])
    print("ttstokenizer:", {k: v for k, v in result["ttstokenizer_eval"].items() if k != "outputs"})


if __name__ == "__main__":
    main()
