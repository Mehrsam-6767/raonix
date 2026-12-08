#!/usr/bin/env bash
# Clone and build llama-server from KRAFTON's llama.cpp fork (raon-1-mini).
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
SRC="$ROOT/runtime/llama.cpp"
FORK_URL="https://github.com/krafton-ai/llama.cpp"
FORK_BRANCH="raon-1-mini"

for tool in git cmake; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "$tool is required. On Debian/Ubuntu: sudo apt install $tool build-essential" >&2
    exit 1
  fi
done
if ! command -v c++ >/dev/null 2>&1 && ! command -v g++ >/dev/null 2>&1; then
  echo "A C++ compiler is required. Try: sudo apt install build-essential" >&2
  exit 1
fi

if [[ "${1:-}" == "--clean" && -d "$SRC" ]]; then
  rm -rf "$SRC"
fi

if [[ ! -d "$SRC/.git" ]]; then
  mkdir -p "$ROOT/runtime"
  echo "Cloning KRAFTON llama.cpp ($FORK_BRANCH, shallow)..."
  git clone --branch "$FORK_BRANCH" --depth 1 "$FORK_URL" "$SRC"
else
  echo "Using existing checkout: $SRC"
fi

echo "Configuring..."
cmake -B "$SRC/build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DLLAMA_CURL=OFF \
  -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_EXAMPLES=OFF \
  -DLLAMA_BUILD_SERVER=ON

echo "Building llama-server (this can take several minutes)..."
cmake --build "$SRC/build" -j "$(nproc 2>/dev/null || echo 4)" --target llama-server

BIN="$SRC/build/bin/llama-server"
if [[ ! -x "$BIN" ]]; then
  echo "Build finished but $BIN was not found." >&2
  exit 1
fi
echo
echo "Built: $BIN"
echo "Raonix finds this automatically. Start it with ./raonix.sh"
