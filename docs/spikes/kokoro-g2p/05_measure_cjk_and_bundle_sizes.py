#!/usr/bin/env python3
"""Spike T03.9 step 5: measure misaki[zh], misaki[ja], and T09.1 frozen-core bundle sizes."""

from __future__ import annotations

import json
import subprocess
import tarfile
import urllib.request
from pathlib import Path

import onnxruntime as rt

REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = REPO_ROOT / ".cache" / "spike-kokoro-g2p"
MODELS_DIR = CACHE_DIR / "models"
OUT_PATH = Path(__file__).resolve().parent / "results" / "05_cjk_and_sizes.json"

UNIDIC_INFO_URL = "https://raw.githubusercontent.com/polm/unidic-py/master/dicts.json"
OPENJTALK_DIC_URL = (
    "https://github.com/r9y9/open_jtalk/releases/download/v1.11.1/open_jtalk_dic_utf_8-1.11.tar.gz"
)


def measure_venv_dists(py_exe: Path) -> dict[str, object]:
    code = """
import importlib.metadata, json
from pathlib import Path
rows = {}
total = 0
for d in importlib.metadata.distributions():
    name = d.metadata['Name']
    size = 0
    seen = set()
    for f in (d.files or []):
        p = Path(d.locate_file(f))
        if p.is_file() and p not in seen:
            seen.add(p)
            size += p.stat().st_size
    rows[name] = {'version': d.version, 'bytes': size}
    total += size
print(json.dumps({'total_bytes': total, 'packages': rows}, sort_keys=True))
"""
    res = subprocess.run([str(py_exe), "-c", code], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def test_zh_g2p() -> dict[str, object]:
    py_exe = CACHE_DIR / "venv-zh" / "bin" / "python"
    v1_sess = rt.InferenceSession(str(MODELS_DIR / "kokoro-v1.0.onnx"), providers=["CPUExecutionProvider"])
    v1_vocab = set(json.loads(v1_sess.get_modelmeta().custom_metadata_map["kokoro_config"])["vocab"].keys())
    zh_sess = rt.InferenceSession(str(MODELS_DIR / "kokoro-v1.1-zh.onnx"), providers=["CPUExecutionProvider"])
    zh_vocab = set(json.loads(zh_sess.get_modelmeta().custom_metadata_map["kokoro_config"])["vocab"].keys())

    sample = "千里之行，始于足下。2026年。"
    code = f"""
import json
from misaki import zh
g_legacy = zh.ZHG2P(version=None)
g_v11 = zh.ZHG2P(version='1.1')
p_legacy, _ = g_legacy({sample!r})
p_v11, _ = g_v11({sample!r})
print(json.dumps({{'legacy': p_legacy, 'v1_1': p_v11}}, ensure_ascii=False))
"""
    res = subprocess.run([str(py_exe), "-c", code], capture_output=True, text=True, check=True)
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
    out = json.loads(lines[-1])
    return {
        "sample_text": sample,
        "stray_stdout_lines": lines[:-1],
        "legacy_v1_0_phonemes": out["legacy"],
        "legacy_missing_in_v1_0_vocab": sorted({c for c in out["legacy"] if c not in v1_vocab}),
        "legacy_missing_in_v1_1_zh_vocab": sorted({c for c in out["legacy"] if c not in zh_vocab}),
        "v1_1_phonemes": out["v1_1"],
        "v1_1_missing_in_v1_0_vocab": sorted({c for c in out["v1_1"] if c not in v1_vocab}),
        "v1_1_missing_in_v1_1_zh_vocab": sorted({c for c in out["v1_1"] if c not in zh_vocab}),
    }


def inspect_ja_details() -> dict[str, object]:
    py_exe = CACHE_DIR / "venv-ja" / "bin" / "python"
    # Verify `from misaki import ja` fails immediately without pyopenjtalk even for cutlet
    ja_imp = subprocess.run(
        [str(py_exe), "-c", "from misaki import ja"],
        capture_output=True,
        text=True,
    )

    with urllib.request.urlopen(UNIDIC_INFO_URL, timeout=20) as r:
        dicts_json = json.loads(r.read())
    unidic_url = dicts_json["latest"]["url"]
    unidic_ver = dicts_json["latest"]["version"]

    r_uni = urllib.request.urlopen(urllib.request.Request(unidic_url, method="HEAD"), timeout=20)
    unidic_zip_bytes = int(r_uni.headers.get("Content-Length", 0))

    r_oj = urllib.request.urlopen(urllib.request.Request(OPENJTALK_DIC_URL, method="HEAD"), timeout=20)
    oj_tar_bytes = int(r_oj.headers.get("Content-Length", 0))

    # Inspect pyopenjtalk sdist if present (download if needed)
    sdist_path = CACHE_DIR / "pyopenjtalk-0.4.1.tar.gz"
    if not sdist_path.exists():
        with urllib.request.urlopen("https://pypi.org/pypi/pyopenjtalk/0.4.1/json", timeout=20) as r:
            pj = json.loads(r.read())
        url = [u["url"] for u in pj["urls"] if u["packagetype"] == "sdist"][0]
        urllib.request.urlretrieve(url, sdist_path)

    sub_licenses = {}
    with tarfile.open(sdist_path, "r:gz") as tf:
        for member_name in [
            "pyopenjtalk-0.4.1/lib/hts_engine_API/src/COPYING",
            "pyopenjtalk-0.4.1/lib/open_jtalk/src/COPYING",
            "pyopenjtalk-0.4.1/lib/open_jtalk/src/mecab/COPYING",
            "pyopenjtalk-0.4.1/lib/open_jtalk/src/mecab-naist-jdic/COPYING",
        ]:
            txt = tf.extractfile(member_name).read().decode("utf-8", errors="replace")  # type: ignore[union-attr]
            sub_licenses[member_name.split("/")[-2]] = txt.splitlines()[:12]

    return {
        "misaki_ja_import_without_pyopenjtalk_rc": ja_imp.returncode,
        "misaki_ja_import_stderr": ja_imp.stderr.strip().splitlines()[-1] if ja_imp.stderr else "",
        "unidic_latest_version": unidic_ver,
        "unidic_zip_url": unidic_url,
        "unidic_zip_bytes": unidic_zip_bytes,
        "unidic_documented_unpacked_mb": 770,
        "openjtalk_dic_url": OPENJTALK_DIC_URL,
        "openjtalk_dic_tgz_bytes": oj_tar_bytes,
        "pyopenjtalk_sdist_bytes": sdist_path.stat().st_size,
        "pyopenjtalk_bundled_component_notices": sub_licenses,
    }


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    sizes_clean = measure_venv_dists(CACHE_DIR / "venv-clean" / "bin" / "python")
    sizes_zh = measure_venv_dists(CACHE_DIR / "venv-zh" / "bin" / "python")
    sizes_ja = measure_venv_dists(CACHE_DIR / "venv-ja" / "bin" / "python")
    sizes_full = measure_venv_dists(CACHE_DIR / "venv-full" / "bin" / "python")

    zh_eval = test_zh_g2p()
    ja_info = inspect_ja_details()

    # Compute clean Kokoro-only Python package footprint (excluding skald-core's unrelated deps if any)
    clean_pkgs = sizes_clean["packages"]  # type: ignore[index]
    kokoro_en_pkgs = [
        "onnxruntime", "flatbuffers", "protobuf", "packaging",
        "misaki", "addict", "regex",
        "spacy", "spacy-legacy", "spacy-loggers", "thinc", "blis", "cymem", "murmurhash",
        "preshed", "catalogue", "confection", "srsly", "wasabi", "weasel", "cloudpathlib",
        "smart-open", "wrapt", "en_core_web_sm", "typer", "click", "shellingham", "rich",
        "markdown-it-py", "mdurl", "pygments", "tqdm", "jinja2", "markupsafe",
        "num2words", "docopt",
    ]
    kokoro_en_bytes = sum(clean_pkgs[k]["bytes"] for k in kokoro_en_pkgs if k in clean_pkgs)

    espeak_03 = json.loads(
        (Path(__file__).resolve().parent / "results" / "03_espeak_subprocess.json").read_text(encoding="utf-8")
    )
    bart_04 = json.loads(
        (Path(__file__).resolve().parent / "results" / "04_permissive_fallbacks.json").read_text(encoding="utf-8")
    )

    result = {
        "venv_sizes": {
            "venv_clean": sizes_clean,
            "venv_zh": sizes_zh,
            "venv_ja_partial_without_unidic_download_or_pyopenjtalk": sizes_ja,
            "venv_full": sizes_full,
        },
        "kokoro_en_site_packages_bytes": kokoro_en_bytes,
        "zh_eval": zh_eval,
        "ja_details": ja_info,
        "bundle_components_bytes": {
            "kokoro_v1_0_fp32_onnx": (MODELS_DIR / "kokoro-v1.0.onnx").stat().st_size,
            "kokoro_v1_0_fp16_onnx": (MODELS_DIR / "kokoro-v1.0.fp16.onnx").stat().st_size,
            "kokoro_v1_0_int8_onnx": (MODELS_DIR / "kokoro-v1.0.int8.onnx").stat().st_size,
            "voices_v1_0_bin": (MODELS_DIR / "voices-v1.0.bin").stat().st_size,
            "kokoro_v1_1_zh_fp32_onnx": (MODELS_DIR / "kokoro-v1.1-zh.onnx").stat().st_size,
            "voices_v1_1_zh_bin": (MODELS_DIR / "voices-v1.1-zh.bin").stat().st_size,
            "espeak_ng_linux_stripped_plus_data": (
                espeak_03["artifacts"]["linux_build"]["binary_stripped_bytes"]
                + espeak_03["artifacts"]["linux_build"]["data_dir_bytes"]
            ),
            "espeak_ng_linux_tar_xz": espeak_03["artifacts"]["linux_build"]["tar_xz_bytes"],
            "espeak_ng_win_msi": espeak_03["artifacts"]["msi"]["size_bytes"],
            "peterreid_bart_onnx_enc_plus_dec": bart_04["peterreid_bart_onnx_eval"][
                "decoder_without_past_plus_encoder_bytes"
            ],
            "cmu_misaki_us_json": bart_04["artifacts"]["cmu_misaki_us"]["size_bytes"],
            "misaki_zh_deps_installed": sizes_zh["total_bytes"] - sizes_zh["packages"]["misaki"]["bytes"],  # type: ignore[index]
        },
    }

    OUT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    print("kokoro_en_site_packages_MB:", round(kokoro_en_bytes / 1024 / 1024, 2))
    print("zh_total_MB:", round(sizes_zh["total_bytes"] / 1024 / 1024, 2))
    print("ja_partial_MB:", round(sizes_ja["total_bytes"] / 1024 / 1024, 2))
    print("zh_eval:", zh_eval)
    print("ja_import_rc:", ja_info["misaki_ja_import_without_pyopenjtalk_rc"], ja_info["misaki_ja_import_stderr"])


if __name__ == "__main__":
    main()
