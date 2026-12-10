#!/usr/bin/env bash
# Reassemble the GGUF from the parts attached to a Raonix GitHub release.
#
#   ./scripts/join-model.sh [directory-of-parts]
#
# Verifies SHA256SUMS (if present) and the final model checksum.
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
PARTS="${1:-$ROOT/dist/model-parts}"
MODEL_NAME="${RAONIX_MODEL:-raon-1-mini-IQ4_XS.gguf}"
TARGET="$ROOT/models/$MODEL_NAME"
EXPECTED="15d2fca1851f66296d29f2d0db39d9a09762c78a76209cd28c4f4e9ce29e38ff"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi
}

shopt -s nullglob
files=("$PARTS"/*.part)
if (( ${#files[@]} == 0 )); then
  echo "No .part files found in $PARTS" >&2
  echo "Download them from the release, then run this script again." >&2
  exit 1
fi

if [[ -f "$PARTS/SHA256SUMS" ]]; then
  echo "Checking part checksums…"
  (cd "$PARTS" && sha256 -c SHA256SUMS)
fi

mkdir -p "$ROOT/models"
tmp="$TARGET.part"
echo "Joining ${#files[@]} parts into $(basename "$TARGET")…"
cat "${files[@]}" > "$tmp"
actual="$(sha256 "$tmp" | cut -d' ' -f1)"
if [[ "$actual" != "$EXPECTED" ]]; then
  echo "Checksum mismatch: expected $EXPECTED, got $actual" >&2
  echo "The file was left as $tmp so you can retry." >&2
  exit 1
fi
mv "$tmp" "$TARGET"
echo "Model ready: $TARGET"
echo "Start Raonix with ./raonix.sh"
