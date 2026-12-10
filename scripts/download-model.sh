#!/usr/bin/env bash
# Download a Raon-1 mini GGUF into models/ (resumable, checksum-verified).
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
MODEL_DIR="$ROOT/models"
MODEL="${1:-${RAONIX_MODEL:-raon-1-mini-IQ4_XS.gguf}}"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi
}
BASE="https://huggingface.co/KRAFTON/Raon-1-mini-gguf/resolve/main"

case "$MODEL" in
  raon-1-mini-IQ4_XS.gguf)
    SHA256="15d2fca1851f66296d29f2d0db39d9a09762c78a76209cd28c4f4e9ce29e38ff" ;;
  raon-1-mini-Q4_K_M.gguf)
    SHA256="38e9910ce20dc2a48b88f017b2348d76a093775550f267ef60f12a8e56e704c8" ;;
  raon-1-mini-Q5_K_M.gguf)
    SHA256="10ac74c67308b95ca780e29582f8ee27b172878ea00c93f89dbe6d101fe4286a" ;;
  raon-1-mini-Q6_K.gguf)
    SHA256="eb20e58b4b9e0baa1052c3ed024139fd235310572ae15b59d5232dea58ee2ebe" ;;
  raon-1-mini-Q8_0.gguf)
    SHA256="8314a4282661ba312bb710048b90cf0121477e673c177a95e92de5b83f08c2d4" ;;
  *)
    SHA256="" ;;
esac

mkdir -p "$MODEL_DIR"
TARGET="$MODEL_DIR/$MODEL"

if [[ -f "$TARGET" ]] && [[ -z "$SHA256" || "$(sha256 "$TARGET" | cut -d' ' -f1)" == "$SHA256" ]]; then
  echo "Model already present: $TARGET"
  exit 0
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "curl is required. Install it with: sudo apt install curl" >&2
  exit 1
fi

echo "Downloading $MODEL (~16 GB for IQ4_XS) from Hugging Face..."
echo "This can take a long time. The download resumes if interrupted."
echo

# Hugging Face may require a token for gated repos. HF_TOKEN is optional.
CURL_ARGS=(-L --fail --retry 5 --retry-delay 3 --continue-at - --progress-bar -o "$TARGET.part")
if [[ -n "${HF_TOKEN:-}" ]]; then
  CURL_ARGS+=(-H "Authorization: Bearer $HF_TOKEN")
fi
curl "${CURL_ARGS[@]}" "$BASE/$MODEL?download=true"

if [[ -n "$SHA256" ]]; then
  echo "Verifying checksum..."
  ACTUAL="$(sha256 "$TARGET.part" | cut -d' ' -f1)"
  if [[ "$ACTUAL" != "$SHA256" ]]; then
    rm -f "$TARGET.part"
    echo "Checksum mismatch. Expected $SHA256, got $ACTUAL." >&2
    exit 1
  fi
fi

mv "$TARGET.part" "$TARGET"
echo "Downloaded: $TARGET"
