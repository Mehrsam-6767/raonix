#!/usr/bin/env bash
# One-time setup: check Python/Tk, download the model, build the server.
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
SKIP_MODEL=0
SKIP_SERVER=0
DESKTOP=0
MODEL="${RAONIX_MODEL:-raon-1-mini-IQ4_XS.gguf}"

for arg in "$@"; do
  case "$arg" in
    --skip-model) SKIP_MODEL=1 ;;
    --skip-server) SKIP_SERVER=1 ;;
    --desktop) DESKTOP=1 ;;
    --model=*) MODEL="${arg#--model=}" ;;
    -h|--help)
      cat <<EOF
Usage: ./scripts/setup.sh [options]

  --model=FILE      GGUF to download (default: raon-1-mini-IQ4_XS.gguf)
  --skip-model      Do not download the model
  --skip-server     Do not build llama-server
  --desktop         Install a desktop / applications-menu shortcut
  -h, --help        Show this help

Models: raon-1-mini-IQ4_XS.gguf (16 GB, default)
        raon-1-mini-Q4_K_M.gguf (20 GB)
        raon-1-mini-Q5_K_M.gguf (22 GB)
        raon-1-mini-Q6_K.gguf (26 GB)
        raon-1-mini-Q8_0.gguf (31 GB)
EOF
      exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

echo "Raonix setup"
echo "Project: $ROOT"
echo

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required." >&2
  exit 1
fi
if ! python3 -c 'import tkinter' >/dev/null 2>&1; then
  echo "Tkinter is missing. On Debian/Ubuntu: sudo apt install python3-tk" >&2
  exit 1
fi
echo "Python and Tkinter: OK"

if [[ "$SKIP_MODEL" -eq 0 ]]; then
  "$ROOT/scripts/download-model.sh" "$MODEL"
else
  echo "Skipping model download."
fi

if [[ "$SKIP_SERVER" -eq 0 ]]; then
  if [[ -x "$ROOT/runtime/bin/llama-server" || -x "$ROOT/runtime/llama.cpp/build/bin/llama-server" ]]; then
    echo "llama-server already present."
  else
    "$ROOT/scripts/build-server.sh"
  fi
else
  echo "Skipping server build."
fi

chmod +x "$ROOT/raonix.sh" "$ROOT"/scripts/*.sh

if [[ "$DESKTOP" -eq 1 ]]; then
  "$ROOT/scripts/install-desktop.sh"
fi

echo
echo "Done. Launch Raonix with:"
echo "  cd \"$ROOT\" && ./raonix.sh"
