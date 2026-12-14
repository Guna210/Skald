"""Build the portable win64 zip for espeak-ng 1.52.0 from the official MSI."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ESPEAK_VERSION = "1.52.0"
ESPEAK_COMMIT = "4870adfa25b1a32b4361592f1be8a40337c58d6c"
MSI_URL = "https://github.com/espeak-ng/espeak-ng/releases/download/1.52.0/espeak-ng.msi"
MSI_SIZE = 12765862
MSI_SHA256 = "7f673c709ea5dd579d3b5ebb98688cc575328a6ab7438d2bc405b88cedaeafb9"

LICENSE_FILES: dict[str, str] = {
    "COPYING": "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",
    "COPYING.APACHE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "COPYING.BSD2": "a8b0c1c7d7af6c0415c068be8cf373799d1a42b0707b79dc4ccfcaf593cd902d",
    "COPYING.UCD": "be029c50df83105a810e391778b6edcb522d6cb4b4e142332aca54437a499bf7",
}

BUILTIN_OS_DLLS = {
    "kernel32.dll",
    "user32.dll",
    "advapi32.dll",
    "shell32.dll",
    "ole32.dll",
    "oleaut32.dll",
    "gdi32.dll",
    "winmm.dll",
    "ws2_32.dll",
    "ntdll.dll",
    "ucrtbase.dll",
    "rpcrt4.dll",
    "shlwapi.dll",
    "bcrypt.dll",
    "crypt32.dll",
}

ARCHIVE_NAME = f"espeak-ng-{ESPEAK_VERSION}-win64"
ZIP_DATE_TIME = (2024, 12, 13, 0, 0, 0)
CHUNK_SIZE = 65536
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
USER_AGENT = "Skald-espeak-builder/1.0"


def _run(
    argv: list[str],
    *,
    input_text: str | None = None,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    kwargs: dict[str, object] = {}
    if os.name == "nt" and CREATE_NO_WINDOW:
        kwargs["creationflags"] = CREATE_NO_WINDOW
    return subprocess.run(
        argv,
        input=input_text,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=check,
        **kwargs,  # type: ignore[arg-type]
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _download_file(url: str, dest: Path, timeout: int = 120) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(f"{dest.name}.part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, part.open("wb") as out:
            while chunk := resp.read(CHUNK_SIZE):
                out.write(chunk)
        os.replace(part, dest)
    except Exception:
        part.unlink(missing_ok=True)
        raise


def _find_objdump() -> Path:
    candidates: list[Path] = []
    for tool_name in ("objdump", "llvm-objdump"):
        found = shutil.which(tool_name)
        if found:
            candidates.append(Path(found))
    candidates.extend(
        [
            Path(r"C:\msys64\mingw64\bin\objdump.exe"),
            Path(r"C:\msys64\ucrt64\bin\objdump.exe"),
            Path(r"C:\msys64\usr\bin\objdump.exe"),
            Path(r"C:\ProgramData\mingw64\mingw64\bin\objdump.exe"),
            Path(r"C:\Strawberry\c\bin\objdump.exe"),
            Path(r"C:\Program Files\Git\mingw64\bin\objdump.exe"),
        ]
    )
    for cand in candidates:
        if cand.is_file():
            return cand
    raise RuntimeError(
        "objdump not found on PATH or standard Windows runner locations; cannot verify PE imports"
    )


def _inspect_pe_imports(
    objdump_bin: Path, binary_path: Path, *, verbose: bool = True
) -> tuple[list[str], list[str]]:
    res = _run([str(objdump_bin), "-p", str(binary_path)], check=True)
    hard_imports: list[str] = []
    delay_imports: list[str] = []
    section: str | None = None
    printed_lines: list[str] = []

    for raw_line in res.stdout.splitlines():
        stripped = raw_line.strip()
        lower = stripped.lower()
        if "delay import" in lower and (
            "table" in lower or "directory" in lower or lower.startswith("the ")
        ):
            section = "delay"
            printed_lines.append(raw_line)
            continue
        if "import table" in lower or "import directory" in lower:
            section = "hard"
            printed_lines.append(raw_line)
            continue
        if lower.startswith("the ") or lower.startswith("export ") or lower.startswith("resource "):
            section = None

        match = re.match(r"^\s*DLL Name:\s*(\S+)", raw_line, flags=re.IGNORECASE)
        if match:
            dll_name = match.group(1)
            printed_lines.append(raw_line)
            if section == "delay":
                if dll_name not in delay_imports:
                    delay_imports.append(dll_name)
            else:
                if dll_name not in hard_imports:
                    hard_imports.append(dll_name)

    if verbose:
        print(f"--- objdump -p import summary for {binary_path.name} ---")
        for line in printed_lines:
            print(line)
        hard_has_mbrola = any(d.lower() == "mbrola.dll" for d in hard_imports)
        delay_has_mbrola = any(d.lower() == "mbrola.dll" for d in delay_imports)
        print(
            f"mbrola.dll status for {binary_path.name}: "
            f"hard_import={hard_has_mbrola}, delay_import={delay_has_mbrola}"
        )

    return hard_imports, delay_imports


def _is_builtin_os_dll(dll_name: str) -> bool:
    lower = dll_name.lower()
    if lower in BUILTIN_OS_DLLS:
        return True
    return lower.startswith(("api-ms-win-", "ext-ms-win-"))


def _parse_ver_key(ver_str: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in ver_str.split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def _find_vc_redist_dirs() -> list[tuple[str, Path]]:
    roots: list[Path] = []
    vswhere = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
    if vswhere.is_file():
        res = _run(
            [str(vswhere), "-latest", "-products", "*", "-property", "installationPath"],
            check=False,
        )
        for line in res.stdout.splitlines():
            p = line.strip()
            if p:
                roots.append(Path(p))

    for base in (
        Path(r"C:\Program Files\Microsoft Visual Studio"),
        Path(r"C:\Program Files (x86)\Microsoft Visual Studio"),
    ):
        if base.is_dir():
            for child in base.glob("*/*"):
                if child.is_dir() and child not in roots:
                    roots.append(child)

    found: list[tuple[str, Path]] = []
    for root in roots:
        msvc_root = root / "VC" / "Redist" / "MSVC"
        if not msvc_root.is_dir():
            continue
        for ver_dir in msvc_root.iterdir():
            if not ver_dir.is_dir():
                continue
            x64_dir = ver_dir / "x64"
            if not x64_dir.is_dir():
                continue
            for crt_dir in sorted(x64_dir.glob("Microsoft.VC143.CRT")):
                if crt_dir.is_dir():
                    found.append((ver_dir.name, crt_dir))
            for crt_dir in sorted(x64_dir.glob("Microsoft.VC14*.CRT")):
                if crt_dir.is_dir() and (ver_dir.name, crt_dir) not in found:
                    found.append((ver_dir.name, crt_dir))

    found.sort(
        key=lambda item: (item[1].name.lower() == "microsoft.vc143.crt", _parse_ver_key(item[0])),
        reverse=True,
    )
    return found


def _lookup_redist_dll(
    dll_name: str, redist_dirs: list[tuple[str, Path]]
) -> tuple[str, Path] | None:
    target = dll_name.lower()
    for ver, crt_dir in redist_dirs:
        for entry in crt_dir.iterdir():
            if entry.is_file() and entry.name.lower() == target:
                return ver, entry
    return None


def _extract_msi(msi_path: Path, extract_dir: Path, log_path: Path) -> None:
    extract_dir.mkdir(parents=True, exist_ok=True)
    target_dir = str(extract_dir.resolve()).rstrip("\\/")
    cmd = [
        "msiexec",
        "/a",
        str(msi_path.resolve()),
        "/qn",
        f"TARGETDIR={target_dir}",
        "/l*v",
        str(log_path.resolve()),
    ]
    res = _run(cmd, check=False)
    if res.returncode != 0:
        print(f"error: msiexec failed with exit code {res.returncode}", file=sys.stderr)
        if res.stdout:
            print(res.stdout, file=sys.stderr)
        if res.stderr:
            print(res.stderr, file=sys.stderr)
        if log_path.is_file():
            tail = log_path.read_text(encoding="utf-16", errors="replace").splitlines()[-80:]
            print("--- msiexec log tail ---", file=sys.stderr)
            for line in tail:
                print(line, file=sys.stderr)
        raise RuntimeError(f"msiexec administrative extract failed ({res.returncode})")


def _pack_zip(stage_dir: Path, zip_path: Path) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(
        (p for p in stage_dir.rglob("*") if not p.is_dir()),
        key=lambda p: p.relative_to(stage_dir.parent).as_posix(),
    )
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for file_path in files:
            if file_path.is_symlink():
                raise ValueError(f"Symlink not allowed in win64 archive: {file_path}")
            arcname = file_path.relative_to(stage_dir.parent).as_posix()
            info = zipfile.ZipInfo(filename=arcname, date_time=ZIP_DATE_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            zf.writestr(info, file_path.read_bytes())


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_root = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.filename.startswith(("/", "\\")) or ".." in Path(info.filename).parts:
                raise ValueError(f"Unsafe zip member path: {info.filename!r}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"Symlink not allowed in zip: {info.filename!r}")
            target = (dest_root / info.filename).resolve()
            if dest_root not in target.parents and target != dest_root:
                raise ValueError(f"Zip slip rejected: {info.filename!r}")
        zf.extractall(dest_root)


def build_win64(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{ARCHIVE_NAME}.zip"
    objdump_bin = _find_objdump()
    print(f"Using objdump: {objdump_bin}")

    with tempfile.TemporaryDirectory(prefix="espeak_win_") as tmp:
        work_dir = Path(tmp)
        msi_path = work_dir / "espeak-ng.msi"
        extract_dir = work_dir / "msi_extract"
        msi_log = work_dir / "msiexec.log"
        stage_dir = work_dir / "stage" / ARCHIVE_NAME
        stage_dir.mkdir(parents=True, exist_ok=True)

        print(f"Downloading {MSI_URL}...")
        _download_file(MSI_URL, msi_path)
        actual_size = msi_path.stat().st_size
        actual_sha = _sha256_file(msi_path)
        print(f"Downloaded espeak-ng.msi: size={actual_size}, sha256={actual_sha}")
        if actual_size != MSI_SIZE:
            raise RuntimeError(f"MSI size mismatch: expected {MSI_SIZE}, got {actual_size}")
        if actual_sha != MSI_SHA256:
            raise RuntimeError(f"MSI SHA-256 mismatch: expected {MSI_SHA256}, got {actual_sha}")

        print("Running administrative msiexec extract...")
        _extract_msi(msi_path, extract_dir, msi_log)

        exe_matches = [p for p in extract_dir.rglob("*") if p.is_file() and p.name.lower() == "espeak-ng.exe"]
        dll_matches = [p for p in extract_dir.rglob("*") if p.is_file() and p.name.lower() == "libespeak-ng.dll"]
        data_matches = [p for p in extract_dir.rglob("*") if p.is_dir() and p.name.lower() == "espeak-ng-data"]
        all_msi_dlls = sorted(p for p in extract_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".dll")

        print("--- All DLLs inside extracted MSI ---")
        for dll in all_msi_dlls:
            print(f"  {dll.relative_to(extract_dir).as_posix()} ({dll.stat().st_size} bytes)")

        if len(exe_matches) != 1:
            raise RuntimeError(f"Expected 1 espeak-ng.exe in MSI, found {exe_matches}")
        if len(dll_matches) != 1:
            raise RuntimeError(f"Expected 1 libespeak-ng.dll in MSI, found {dll_matches}")
        if len(data_matches) != 1:
            raise RuntimeError(f"Expected 1 espeak-ng-data dir in MSI, found {data_matches}")

        msi_exe = exe_matches[0]
        msi_lib = dll_matches[0]
        msi_data = data_matches[0]

        shutil.copy2(msi_exe, stage_dir / "espeak-ng.exe")
        shutil.copytree(msi_data, stage_dir / "espeak-ng-data")

        staged_dll_sources: dict[str, tuple[Path, str]] = {}
        for msi_dll in all_msi_dlls:
            dest_dll = stage_dir / msi_dll.name
            shutil.copy2(msi_dll, dest_dll)
            staged_dll_sources[msi_dll.name.lower()] = (dest_dll, "MSI")

        exe_hard, _ = _inspect_pe_imports(objdump_bin, msi_exe, verbose=True)
        lib_hard, _ = _inspect_pe_imports(objdump_bin, msi_lib, verbose=True)

        redist_dirs: list[tuple[str, Path]] | None = None
        vc_versions_used: list[str] = []
        queue: list[str] = list(exe_hard) + list(lib_hard)
        seen_dlls: set[str] = set()

        while queue:
            dll_name = queue.pop(0)
            dll_key = dll_name.lower()
            if dll_key in seen_dlls or _is_builtin_os_dll(dll_key):
                continue
            seen_dlls.add(dll_key)

            if dll_key not in staged_dll_sources:
                if redist_dirs is None:
                    redist_dirs = _find_vc_redist_dirs()
                    print(
                        "Discovered VS CRT redist dirs: "
                        + (", ".join(f"{v} ({p})" for v, p in redist_dirs) or "(none)")
                    )
                hit = _lookup_redist_dll(dll_name, redist_dirs)
                if hit is None:
                    raise RuntimeError(
                        f"Missing non-OS hard-imported DLL {dll_name!r}: not in MSI or VS VC143 redist"
                    )
                ver, src_dll = hit
                dest_dll = stage_dir / src_dll.name
                shutil.copy2(src_dll, dest_dll)
                staged_dll_sources[dll_key] = (
                    dest_dll,
                    f"VS {src_dll.parent.name} {ver} ({src_dll.parent})",
                )
                if ver not in vc_versions_used:
                    vc_versions_used.append(ver)

            staged_dll_path, _ = staged_dll_sources[dll_key]
            sub_hard, _ = _inspect_pe_imports(objdump_bin, staged_dll_path, verbose=False)
            queue.extend(sub_hard)

        print("--- Final DLLs placed next to espeak-ng.exe ---")
        for dll_key in sorted(staged_dll_sources):
            dll_path, source = staged_dll_sources[dll_key]
            print(
                f"  {dll_path.name}  size={dll_path.stat().st_size}  "
                f"sha256={_sha256_file(dll_path)}  source={source}"
            )
        print(
            "VC++ CRT redist versions used: "
            + (", ".join(vc_versions_used) if vc_versions_used else "MSI only / none from VS")
        )

        for license_name, expected_sha in LICENSE_FILES.items():
            url = f"https://raw.githubusercontent.com/espeak-ng/espeak-ng/{ESPEAK_COMMIT}/{license_name}"
            dest = stage_dir / license_name
            _download_file(url, dest)
            actual = _sha256_file(dest)
            if actual != expected_sha:
                raise RuntimeError(
                    f"License {license_name} SHA-256 mismatch: expected {expected_sha}, got {actual}"
                )

        data_files = [p for p in (stage_dir / "espeak-ng-data").rglob("*") if p.is_file()]
        data_bytes = sum(p.stat().st_size for p in data_files)
        print(f"Staged espeak-ng-data: {len(data_files)} files, {data_bytes} bytes")

        print(f"Packing {zip_path}...")
        _pack_zip(stage_dir, zip_path)

        # Delete extract & stage dirs so smoke test proves full standalone portability.
        shutil.rmtree(extract_dir)
        shutil.rmtree(stage_dir.parent)

        smoke_root = work_dir / "smoke test dir"
        smoke_root.mkdir(parents=True, exist_ok=True)
        _safe_extract_zip(zip_path, smoke_root)
        extracted = smoke_root / ARCHIVE_NAME
        exe_extracted = extracted / "espeak-ng.exe"

        clean_env = dict(os.environ)
        clean_env.pop("ESPEAK_DATA_PATH", None)

        print("--- Smoke test from extracted win64 archive (path with spaces) ---")
        # espeak-ng 1.52.0 PrintVersion() passes path=NULL and hits an uninitialized HKEY RegKey bug
        # on Windows if ESPEAK_DATA_PATH and the registry key are both absent.
        ver_env = dict(clean_env)
        ver_env["ESPEAK_DATA_PATH"] = str(extracted)
        ver_res = _run([str(exe_extracted), "--version"], env=ver_env, check=True)
        ver_out = ver_res.stdout.strip()
        print(f"espeak-ng --version: {ver_out}")
        if ver_res.stderr.strip():
            print(f"espeak-ng --version stderr: {ver_res.stderr.strip()}")
        if ESPEAK_VERSION not in ver_out:
            raise RuntimeError(f"Expected {ESPEAK_VERSION!r} in --version output: {ver_out!r}")

        cli_res = _run(
            [
                str(exe_extracted),
                f"--path={extracted}",
                "--ipa=3",
                "--tie=^",
                "-q",
                "-v",
                "en-us",
                "hello",
            ],
            env=clean_env,
            check=True,
        )
        cli_ipa = cli_res.stdout.strip()
        print(f"espeak-ng CLI IPA: {cli_ipa} (repr={cli_ipa!r})")
        if not cli_ipa:
            raise RuntimeError("Empty IPA output from CLI invocation")

        stdin_res = _run(
            [
                str(exe_extracted),
                f"--path={extracted}",
                "--ipa=3",
                "--tie=^",
                "-q",
                "-v",
                "en-us",
                "--stdin",
            ],
            input_text="hello\n",
            env=clean_env,
            check=True,
        )
        stdin_ipa = stdin_res.stdout.strip()
        print(f"espeak-ng stdin IPA: {stdin_ipa} (repr={stdin_ipa!r})")
        if stdin_ipa != cli_ipa:
            raise RuntimeError(f"stdin IPA {stdin_ipa!r} != CLI IPA {cli_ipa!r}")

        if not (extracted / "COPYING").is_file():
            raise RuntimeError("COPYING missing from extracted archive")

    print("--- Artifact summary ---")
    print(f"{zip_path.name}  size={zip_path.stat().st_size}  sha256={_sha256_file(zip_path)}")
    print(f"upstream espeak-ng.msi  size={MSI_SIZE}  sha256={MSI_SHA256}")
    return zip_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Repack espeak-ng 1.52.0 win64 portable zip.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("dist/espeak-ng"),
        help="Output directory for the built zip.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    if os.name != "nt":
        print("error: build_espeak_ng_win.py must run on Windows", file=sys.stderr)
        return 1
    args = parse_args(argv)
    build_win64(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
