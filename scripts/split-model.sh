#!/usr/bin/env bash
# Split the GGUF into GitHub-release-sized parts (< 2 GiB each).
#
#   ./scripts/split-model.sh [path-to.gguf]
#
# Output: dist/model-parts/<model>.00.part, .01.part, … plus SHA256SUMS.
# Reassemble with ./scripts/join-model.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
MODEL="${1:-$ROOT/models/raon-1-mini-IQ4_XS.gguf}"
OUT="$ROOT/dist/model-parts"
CHUNK="${RAONIX_CHUNK:-1900M}"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi
}

if [[ ! -f "$MODEL" ]]; then
  echo "Model not found: $MODEL" >&2
  echo "Download it first with ./scripts/download-model.sh" >&2
  exit 1
fi

mkdir -p "$OUT"
rm -f "$OUT"/*.part
echo "Splitting $(basename "$MODEL") into $CHUNK parts…"
# split(1) keeps byte order; the parts concatenate back to the exact file.
split -b "$CHUNK" -d -a 2 --additional-suffix=".part" "$MODEL" "$OUT/$(basename "$MODEL")."
(
  cd "$OUT"
  sha256 ./*.part > SHA256SUMS
  sha256 "$MODEL" | awk '{print $1"  '$(basename "$MODEL")'"}' > MODEL.sha256
)
echo
echo "Wrote $(ls "$OUT"/*.part | wc -l) parts to $OUT"
du -sh "$OUT"
