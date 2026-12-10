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
if [[ -n "${RAONIX_CMAKE_GENERATOR:-}" ]]; then
  cmake -S "$SRC" -B "$SRC/build" -G "$RAONIX_CMAKE_GENERATOR" \
    -DCMAKE_BUILD_TYPE=Release \
    -DLLAMA_CURL=OFF \
    -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_BUILD_EXAMPLES=OFF \
    -DLLAMA_BUILD_SERVER=ON
else
  cmake -S "$SRC" -B "$SRC/build" \
    -DCMAKE_BUILD_TYPE=Release \
    -DLLAMA_CURL=OFF \
    -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_BUILD_EXAMPLES=OFF \
    -DLLAMA_BUILD_SERVER=ON
fi

echo "Building llama-server (this can take several minutes)..."
JOBS="$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)"
cmake --build "$SRC/build" -j "$JOBS" --target llama-server

BIN="$SRC/build/bin/llama-server"
if [[ ! -x "$BIN" && -x "$SRC/build/bin/llama-server.exe" ]]; then
  BIN="$SRC/build/bin/llama-server.exe"
fi
if [[ ! -x "$BIN" && -x "$SRC/build/bin/Release/llama-server.exe" ]]; then
  BIN="$SRC/build/bin/Release/llama-server.exe"
fi
if [[ ! -x "$BIN" ]]; then
  echo "Build finished but llama-server was not found under $SRC/build/bin." >&2
  exit 1
fi
echo
echo "Built: $BIN"
echo "Raonix finds this automatically. Start it with ./raonix.sh"
