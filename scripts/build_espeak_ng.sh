#!/usr/bin/env bash
set -euo pipefail

# Build standalone Linux x64 espeak-ng 1.52.0 (text-to-phoneme only) and the
# pinned GPL source tarball from tag 1.52.0.

ESPEAK_VERSION="1.52.0"
ESPEAK_COMMIT="4870adfa25b1a32b4361592f1be8a40337c58d6c"
ESPEAK_REPO="https://github.com/espeak-ng/espeak-ng.git"
COPYING_SHA256="8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903"
TAR_MTIME="@1734048000"

OUT_ARG="${1:-dist/espeak-ng}"
mkdir -p "$OUT_ARG"
OUT_DIR="$(cd -P -- "$OUT_ARG" && pwd)"

PYTHON_BIN="$(command -v python3.12 || command -v python3 || true)"
if [ -z "$PYTHON_BIN" ]; then
  echo "error: python3.12 or python3 is required for smoke-test archive extraction" >&2
  exit 1
fi

WORK_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

REPO_DIR="$WORK_DIR/repo"
SRC_DIR="$WORK_DIR/src"
BUILD_DIR="$WORK_DIR/build"
INSTALL_DIR="$WORK_DIR/install"
ARCHIVE_NAME="espeak-ng-${ESPEAK_VERSION}-linux64"
STAGE_DIR="$WORK_DIR/stage/$ARCHIVE_NAME"
SRC_TARBALL="$OUT_DIR/espeak-ng-${ESPEAK_VERSION}.tar.gz"
LINUX_ARCHIVE="$OUT_DIR/${ARCHIVE_NAME}.tar.xz"

echo "Fetching espeak-ng tag ${ESPEAK_VERSION}..."
git init -q "$REPO_DIR"
git -C "$REPO_DIR" fetch -q --depth=1 "$ESPEAK_REPO" \
  "refs/tags/${ESPEAK_VERSION}:refs/tags/${ESPEAK_VERSION}"

ACTUAL_COMMIT="$(git -C "$REPO_DIR" rev-parse "refs/tags/${ESPEAK_VERSION}^{commit}")"
if [ "$ACTUAL_COMMIT" != "$ESPEAK_COMMIT" ]; then
  echo "error: tag ${ESPEAK_VERSION} resolved to ${ACTUAL_COMMIT}, expected ${ESPEAK_COMMIT}" >&2
  exit 1
fi
echo "Verified tag ${ESPEAK_VERSION} commit: ${ACTUAL_COMMIT}"

echo "Creating GPL source tarball: ${SRC_TARBALL}"
git -C "$REPO_DIR" archive --format=tar --prefix="espeak-ng-${ESPEAK_VERSION}/" "$ESPEAK_COMMIT" \
  | gzip -n -9 > "$SRC_TARBALL"

mkdir -p "$SRC_DIR"
tar -xzf "$SRC_TARBALL" -C "$SRC_DIR" --strip-components=1

echo "Configuring CMake build (text-to-phoneme only, static libespeak-ng)..."
cmake -S "$SRC_DIR" -B "$BUILD_DIR" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$INSTALL_DIR" \
  -DCMAKE_SKIP_INSTALL_RPATH=ON \
  -DBUILD_SHARED_LIBS=OFF \
  -DBUILD_TESTING=OFF \
  -DENABLE_TESTS=OFF \
  -DUSE_ASYNC=OFF \
  -DUSE_MBROLA=OFF \
  -DUSE_LIBSONIC=OFF \
  -DUSE_LIBPCAUDIO=OFF \
  -DUSE_KLATT=OFF \
  -DUSE_SPEECHPLAYER=OFF

echo "Building and installing..."
cmake --build "$BUILD_DIR" -j"$(nproc)"
cmake --install "$BUILD_DIR"

mkdir -p "$STAGE_DIR"
cp "$INSTALL_DIR/bin/espeak-ng" "$STAGE_DIR/espeak-ng"
strip --strip-all "$STAGE_DIR/espeak-ng"
chmod 0755 "$STAGE_DIR/espeak-ng"
cp -R "$INSTALL_DIR/share/espeak-ng-data" "$STAGE_DIR/espeak-ng-data"

for license_file in COPYING COPYING.APACHE COPYING.BSD2 COPYING.UCD; do
  cp "$SRC_DIR/$license_file" "$STAGE_DIR/$license_file"
done

ACTUAL_COPYING_SHA="$(sha256sum "$STAGE_DIR/COPYING" | awk '{print $1}')"
if [ "$ACTUAL_COPYING_SHA" != "$COPYING_SHA256" ]; then
  echo "error: COPYING SHA-256 mismatch: got ${ACTUAL_COPYING_SHA}, expected ${COPYING_SHA256}" >&2
  exit 1
fi

SYMLINKS="$(find "$STAGE_DIR" -type l)"
if [ -n "$SYMLINKS" ]; then
  echo "error: symlinks found in staged folder:" >&2
  echo "$SYMLINKS" >&2
  exit 1
fi

echo "--- ldd output ---"
LDD_OUT="$(ldd "$STAGE_DIR/espeak-ng")"
echo "$LDD_OUT"
if echo "$LDD_OUT" | grep -qE 'libespeak-ng|libpcaudio|libsonic|libpulse|libasound|libmbrola'; then
  echo "error: unwanted shared library dependency detected in espeak-ng" >&2
  exit 1
fi

echo "--- RPATH / RUNPATH check ---"
RPATH_OUT="$(readelf -d "$STAGE_DIR/espeak-ng" | grep -E 'RPATH|RUNPATH' || true)"
if [ -n "$RPATH_OUT" ]; then
  echo "$RPATH_OUT" >&2
  echo "error: unexpected RPATH/RUNPATH entry found in espeak-ng" >&2
  exit 1
fi
echo "(none)"

echo "--- Required GLIBC symbol versions ---"
objdump -T "$STAGE_DIR/espeak-ng" | grep -oE 'GLIBC_[0-9.]+' | sort -Vu || true

BIN_BYTES="$(wc -c < "$STAGE_DIR/espeak-ng")"
DATA_COUNT="$(find "$STAGE_DIR/espeak-ng-data" -type f | wc -l)"
DATA_BYTES="$(find "$STAGE_DIR/espeak-ng-data" -type f -printf '%s\n' | awk '{s+=$1} END {print s+0}')"
echo "Staged binary bytes: ${BIN_BYTES}"
echo "Staged espeak-ng-data: ${DATA_COUNT} files, ${DATA_BYTES} bytes"

echo "Archiving ${LINUX_ARCHIVE}..."
tar --sort=name --mtime="$TAR_MTIME" --owner=0 --group=0 --numeric-owner \
  -C "$WORK_DIR/stage" -cf - "$ARCHIVE_NAME" \
  | xz -9e -T0 > "$LINUX_ARCHIVE"

# Remove build, install, and staging trees so the smoke test proves true relocation.
rm -rf "$BUILD_DIR" "$INSTALL_DIR" "$WORK_DIR/stage"

echo "--- Smoke test from extracted archive (path with spaces) ---"
SMOKE_ROOT="$WORK_DIR/smoke test dir"
mkdir -p "$SMOKE_ROOT"
"$PYTHON_BIN" - "$LINUX_ARCHIVE" "$SMOKE_ROOT" <<'PY'
import sys
import tarfile
from pathlib import Path

archive_path = Path(sys.argv[1])
dest_dir = Path(sys.argv[2])
with tarfile.open(archive_path, "r:*") as tf:
    tf.extractall(dest_dir, filter="data")
PY

EXTRACTED="$SMOKE_ROOT/$ARCHIVE_NAME"
unset ESPEAK_DATA_PATH || true

VERSION_OUT="$("$EXTRACTED/espeak-ng" --version)"
echo "espeak-ng --version: ${VERSION_OUT}"
if [[ "$VERSION_OUT" != *"${ESPEAK_VERSION}"* ]]; then
  echo "error: --version output did not contain ${ESPEAK_VERSION}" >&2
  exit 1
fi

IPA_CLI="$("$EXTRACTED/espeak-ng" --path="$EXTRACTED" --ipa=3 --tie=^ -q -v en-us "hello")"
echo "espeak-ng CLI IPA: ${IPA_CLI}"
if [ -z "${IPA_CLI// /}" ]; then
  echo "error: empty IPA output from CLI argument invocation" >&2
  exit 1
fi

IPA_STDIN="$(printf 'hello\n' | "$EXTRACTED/espeak-ng" --path="$EXTRACTED" --ipa=3 --tie=^ -q -v en-us --stdin)"
echo "espeak-ng stdin IPA: ${IPA_STDIN}"
if [ "$IPA_STDIN" != "$IPA_CLI" ]; then
  echo "error: stdin IPA (${IPA_STDIN}) != CLI IPA (${IPA_CLI})" >&2
  exit 1
fi

if [ ! -f "$EXTRACTED/COPYING" ]; then
  echo "error: COPYING missing from extracted archive" >&2
  exit 1
fi

echo "--- Artifact summary ---"
for artifact in "$LINUX_ARCHIVE" "$SRC_TARBALL"; do
  size_bytes="$(wc -c < "$artifact")"
  sha="$(sha256sum "$artifact" | awk '{print $1}')"
  printf "%s  size=%s  sha256=%s\n" "$(basename "$artifact")" "$size_bytes" "$sha"
done
