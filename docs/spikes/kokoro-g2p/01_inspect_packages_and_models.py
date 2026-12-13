#!/usr/bin/env python3
"""Spike T03.9 step 1: inspect Kokoro/misaki packages, model files, and GPL loading."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

import numpy as np
import onnxruntime as rt

REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = REPO_ROOT / ".cache" / "spike-kokoro-g2p"
MODELS_DIR = CACHE_DIR / "models"
OUT_PATH = Path(__file__).resolve().parent / "results" / "01_packages_and_models.json"

RELEASE_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
RELEASE_ASSETS = [
    "kokoro-v1.0.onnx",
    "kokoro-v1.0.fp16.onnx",
    "kokoro-v1.0.int8.onnx",
    "voices-v1.0.bin",
    "kokoro-v1.1-zh.onnx",
    "kokoro-v1.1-zh.fp16.onnx",
    "kokoro-v1.1-zh.int8.onnx",
    "voices-v1.1-zh.bin",
]

PYPI_PACKAGES = [
    "kokoro-onnx",
    "onnxruntime",
    "misaki",
    "misaki-fork",
    "addict",
    "regex",
    "spacy",
    "num2words",
    "phonemizer",
    "phonemizer-fork",
    "espeakng-loader",
    "fugashi",
    "jaconv",
    "mojimoji",
    "unidic",
    "unidic-lite",
    "pyopenjtalk",
    "jieba",
    "ordered-set",
    "pypinyin",
    "cn2an",
    "pypinyin-dict",
    "proces",
    "ttstokenizer",
    "g2p-en",
    "distance",
    "gruut",
    "gruut-lang-en",
    "gruut-ipa",
    "openphonemizer",
    "deep-phonemizer",
    "cmudict",
    "epitran",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def relativize_repo_paths(text: str) -> str:
    repo_posix = REPO_ROOT.as_posix()
    repo_native = str(REPO_ROOT)
    home_posix = Path.home().as_posix()
    home_native = str(Path.home())
    out = text.replace(repo_native, "<repo>").replace(repo_posix, "<repo>")
    out = out.replace(home_native, "<home>").replace(home_posix, "<home>")
    return out


def download_asset(name: str) -> dict[str, object]:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    dest = MODELS_DIR / name
    url = f"{RELEASE_BASE}/{name}"
    if not dest.exists():
        part = MODELS_DIR / f"{name}.part"
        req = urllib.request.Request(url, headers={"User-Agent": "Skald-Spike/0.1"})
        with urllib.request.urlopen(req, timeout=120) as resp, part.open("wb") as out:
            while chunk := resp.read(1024 * 1024):
                out.write(chunk)
        os.replace(part, dest)
    return {
        "name": name,
        "url": url,
        "size_bytes": dest.stat().st_size,
        "sha256": sha256_file(dest),
    }


def query_pypi(pkg: str) -> dict[str, object]:
    url = f"https://pypi.org/pypi/{pkg}/json"
    req = urllib.request.Request(url, headers={"User-Agent": "Skald-Spike/0.1"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read())
    info = data["info"]
    urls = data.get("urls", [])
    any_wheels = [u["filename"] for u in urls if "none-any.whl" in u["filename"]]
    win312 = [
        u["filename"]
        for u in urls
        if u["filename"].endswith(".whl")
        and "win_amd64" in u["filename"]
        and ("cp312" in u["filename"] or "abi3" in u["filename"] or "py3-none" in u["filename"])
    ]
    lin312 = [
        u["filename"]
        for u in urls
        if u["filename"].endswith(".whl")
        and ("manylinux" in u["filename"] or "linux_x86_64" in u["filename"])
        and ("cp312" in u["filename"] or "abi3" in u["filename"] or "py3-none" in u["filename"])
    ]
    sdists = [u["filename"] for u in urls if u["packagetype"] == "sdist"]
    license_classifiers = [
        c.split("::")[-1].strip()
        for c in (info.get("classifiers") or [])
        if "License ::" in c
    ]
    return {
        "name": info["name"],
        "version": info["version"],
        "license_field": info.get("license"),
        "license_expression": info.get("license_expression"),
        "license_classifiers": license_classifiers,
        "requires_python": info.get("requires_python"),
        "provides_extra": info.get("provides_extra"),
        "requires_dist": info.get("requires_dist"),
        "wheels_py3_none_any": any_wheels,
        "wheels_win_amd64_py312": win312,
        "wheels_linux_x86_64_py312": lin312,
        "sdists": sdists,
        "sdist_only": not (any_wheels or (win312 and lin312)),
    }


def inspect_onnx(path: Path) -> dict[str, object]:
    sess = rt.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    meta = sess.get_modelmeta()
    custom = dict(meta.custom_metadata_map)
    vocab = {}
    raw_cfg = custom.get("kokoro_config") or custom.get("config")
    if raw_cfg:
        vocab = json.loads(raw_cfg).get("vocab", {})
    return {
        "file": path.name,
        "inputs": [{"name": i.name, "shape": i.shape, "type": i.type} for i in sess.get_inputs()],
        "outputs": [{"name": o.name, "shape": o.shape, "type": o.type} for o in sess.get_outputs()],
        "metadata_keys": sorted(custom.keys()),
        "vocab_size": len(vocab),
        "vocab": vocab,
    }


def inspect_voices(path: Path) -> dict[str, object]:
    data = np.load(str(path), allow_pickle=False)
    keys = sorted(data.files)
    by_prefix: dict[str, list[str]] = defaultdict(list)
    shapes = set()
    dtypes = set()
    for k in keys:
        by_prefix[k[:2]].append(k)
        arr = data[k]
        shapes.add(tuple(arr.shape))
        dtypes.add(str(arr.dtype))
    return {
        "file": path.name,
        "allow_pickle_false_ok": True,
        "voice_count": len(keys),
        "shapes": [list(s) for s in sorted(shapes)],
        "dtypes": sorted(dtypes),
        "voices_by_prefix": {k: {"count": len(v), "voices": v} for k, v in sorted(by_prefix.items())},
    }


def get_installed(py_exe: Path) -> dict[str, str]:
    code = (
        "import importlib.metadata, json; "
        "print(json.dumps({d.metadata['Name']: d.version for d in importlib.metadata.distributions()}, sort_keys=True))"
    )
    res = subprocess.run([str(py_exe), "-c", code], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def check_kokoro_nodeps() -> dict[str, object]:
    py_exe = CACHE_DIR / "venv-kokoro-nodeps" / "bin" / "python"
    res = subprocess.run(
        [str(py_exe), "-c", "import kokoro_onnx"],
        capture_output=True,
        text=True,
    )
    return {
        "returncode": res.returncode,
        "stderr": relativize_repo_paths(res.stderr.strip()),
    }


def check_kokoro_inprocess_gpl(model_path: Path, voices_path: Path) -> dict[str, object]:
    py_exe = CACHE_DIR / "venv-full" / "bin" / "python"
    code = f"""
import json, sys, numpy as np
import kokoro_onnx
from kokoro_onnx import Kokoro
k = Kokoro({str(model_path)!r}, {str(voices_path)!r})
maps = [line.strip() for line in open('/proc/self/maps') if 'espeak' in line.lower()]
loaded_mods = sorted(m for m in sys.modules if any(x in m for x in ('espeak', 'phonemizer')))
audio, sr = k.create('həlˈO wˈɜɹld.', voice='af_heart', speed=1.0, is_phonemes=True)
# Also capture raw _infer output for exact ORT comparison
tokens = k.tokenizer.tokenize('həlˈO wˈɜɹld.')
style = k._style_for(k.voices['af_heart'], len(tokens))
raw_audio, raw_dur = k._infer(tokens, style, 1.0)
np.save({str(CACHE_DIR / 'kokoro_ref_raw.npy')!r}, raw_audio)
print(json.dumps({{
    'loaded_gpl_modules': loaded_mods,
    'proc_maps_espeak': maps,
    'create_sample_rate': sr,
    'create_num_samples': int(len(audio)),
    'raw_num_samples': int(len(raw_audio)),
    'raw_dur_len': int(len(raw_dur)) if raw_dur is not None else None,
}}))
"""
    res = subprocess.run([str(py_exe), "-c", code], capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    data["proc_maps_espeak"] = [relativize_repo_paths(line) for line in data["proc_maps_espeak"]]
    return data


def check_clean_ort_equivalence(model_path: Path, voices_path: Path) -> dict[str, object]:
    py_exe = CACHE_DIR / "venv-clean" / "bin" / "python"
    code = f"""
import json, sys, numpy as np, onnxruntime as rt
from misaki import en
g2p = en.G2P(trf=False, british=False, fallback=None)
phonemes, _ = g2p('Hello world.')
sess = rt.InferenceSession({str(model_path)!r}, providers=['CPUExecutionProvider'])
vocab = json.loads(sess.get_modelmeta().custom_metadata_map['kokoro_config'] if 'kokoro_config' in sess.get_modelmeta().custom_metadata_map else sess.get_modelmeta().custom_metadata_map['config'])['vocab']
tokens = [vocab[p] for p in phonemes if p in vocab]
voices = np.load({str(voices_path)!r}, allow_pickle=False)
voice_arr = voices['af_heart']
style = voice_arr[min(len(tokens), len(voice_arr)) - 1]
inputs = {{
    'input_ids': np.array([[0, *tokens, 0]], dtype=np.int64),
    'style': np.asarray(style, dtype=np.float32),
    'speed': np.array([1.0], dtype=np.float32),
}}
outputs = sess.run(None, inputs)
raw_audio = np.asarray(outputs[0]).ravel()
ref_raw = np.load({str(CACHE_DIR / 'kokoro_ref_raw.npy')!r})
max_diff = float(np.max(np.abs(raw_audio - ref_raw)))
maps = [line.strip() for line in open('/proc/self/maps') if 'espeak' in line.lower()]
loaded_mods = sorted(m for m in sys.modules if any(x in m for x in ('espeak', 'phonemizer')))
print(json.dumps({{
    'misaki_phonemes': phonemes,
    'tokens': tokens,
    'loaded_gpl_modules': loaded_mods,
    'proc_maps_espeak': maps,
    'raw_num_samples': int(len(raw_audio)),
    'max_abs_diff_vs_kokoro_onnx': max_diff,
    'exact_equal': bool(np.array_equal(raw_audio, ref_raw)),
}}))
"""
    res = subprocess.run([str(py_exe), "-c", code], capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    data["proc_maps_espeak"] = [relativize_repo_paths(line) for line in data["proc_maps_espeak"]]
    return data


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    pypi_info = {pkg: query_pypi(pkg) for pkg in PYPI_PACKAGES}
    assets = [download_asset(name) for name in RELEASE_ASSETS]

    onnx_info = {}
    for name in ["kokoro-v1.0.onnx", "kokoro-v1.0.fp16.onnx", "kokoro-v1.0.int8.onnx", "kokoro-v1.1-zh.onnx"]:
        onnx_info[name] = inspect_onnx(MODELS_DIR / name)

    v1_vocab = onnx_info["kokoro-v1.0.onnx"]["vocab"]
    zh_vocab = onnx_info["kokoro-v1.1-zh.onnx"]["vocab"]
    vocab_diff = {
        "only_in_v1_0": sorted(set(v1_vocab) - set(zh_vocab)),
        "only_in_v1_1_zh": sorted(set(zh_vocab) - set(v1_vocab)),
        "shared_count": len(set(v1_vocab) & set(zh_vocab)),
    }

    voices_info = {
        "voices-v1.0.bin": inspect_voices(MODELS_DIR / "voices-v1.0.bin"),
        "voices-v1.1-zh.bin": inspect_voices(MODELS_DIR / "voices-v1.1-zh.bin"),
    }

    venvs = {}
    for name in ["venv-full", "venv-clean", "venv-zh", "venv-ja", "venv-permissive"]:
        venvs[name] = get_installed(CACHE_DIR / name / "bin" / "python")

    gpl_proof = {
        "kokoro_onnx_nodeps_import": check_kokoro_nodeps(),
        "kokoro_onnx_inprocess": check_kokoro_inprocess_gpl(
            MODELS_DIR / "kokoro-v1.0.onnx", MODELS_DIR / "voices-v1.0.bin"
        ),
        "clean_ort_direct": check_clean_ort_equivalence(
            MODELS_DIR / "kokoro-v1.0.onnx", MODELS_DIR / "voices-v1.0.bin"
        ),
    }

    # Trim full vocab maps from output except summary + diff + v1.0 vocab list for downstream checks
    result = {
        "python": sys.version,
        "venvs_installed": venvs,
        "pypi": pypi_info,
        "model_files_v1_1": assets,
        "onnx_models": onnx_info,
        "vocab_diff_v1_0_vs_v1_1_zh": vocab_diff,
        "voices": voices_info,
        "gpl_and_ort_proof": gpl_proof,
    }
    OUT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    print("GPL modules loaded by kokoro_onnx:", gpl_proof["kokoro_onnx_inprocess"]["loaded_gpl_modules"])
    print("Clean ORT max_abs_diff:", gpl_proof["clean_ort_direct"]["max_abs_diff_vs_kokoro_onnx"])


if __name__ == "__main__":
    main()
