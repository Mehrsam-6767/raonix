#!/usr/bin/env bash
# Clone and build llama-server from KRAFTON's llama.cpp fork (raon-1-mini).
# Builds with a GPU backend matched to the host platform so integrated
# Intel/AMD (OpenCL) and Apple (Metal) GPUs are used automatically.
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
SRC="$ROOT/runtime/llama.cpp"
FORK_URL="https://github.com/krafton-ai/llama.cpp"
FORK_BRANCH="raon-1-mini"

OS_NAME="$(uname -s)"

for tool in git cmake; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "$tool is required." >&2
    exit 1
  fi
done
if ! command -v c++ >/dev/null 2>&1 && ! command -v g++ >/dev/null 2>&1; then
  echo "A C++ compiler is required." >&2
  exit 1
fi

# Pick a GPU backend matched to the platform. llama-server auto-detects the
# integrated GPU at runtime when built with the matching backend and launched
# with -ngl > 0 (Raonix always passes -ngl 999).
GPU_BACKEND="${RAONIX_GPU_BACKEND:-}"
if [[ -z "$GPU_BACKEND" ]]; then
  case "$OS_NAME" in
    Darwin)   GPU_BACKEND="metal" ;;
    Linux)    GPU_BACKEND="opencl" ;;
    *)        GPU_BACKEND="opencl" ;;
  esac
fi
echo "GPU backend: $GPU_BACKEND (host: $OS_NAME)"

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

configure_build() {
  local backend="$1"
  local args=(
    -S "$SRC" -B "$SRC/build"
    -DCMAKE_BUILD_TYPE=Release
    -DLLAMA_CURL=OFF
    -DLLAMA_BUILD_TESTS=OFF
    -DLLAMA_BUILD_EXAMPLES=OFF
    -DLLAMA_BUILD_SERVER=ON
  )
  case "$backend" in
    metal)   args+=(-DGGML_METAL=ON) ;;
    opencl)  args+=(-DGGML_OPENCL=ON) ;;
    sycl)    args+=(-DGGML_SYCL=ON) ;;
    hip)     args+=(-DGGML_HIP=ON) ;;
    cuda)    args+=(-DGGML_CUDA=ON) ;;
    none|*)  : ;;
  esac
  if [[ -n "${RAONIX_CMAKE_GENERATOR:-}" ]]; then
    args=(-G "$RAONIX_CMAKE_GENERATOR" "${args[@]}")
  fi
  cmake "${args[@]}"
}

# Try the requested GPU backend; if anything fails (configure or build,
# e.g. OpenCL headers missing on Windows), fall back to a CPU-only build
# so the release still ships.
GPU_BACKEND="${RAONIX_GPU_BACKEND:-}"
if [[ -z "$GPU_BACKEND" ]]; then
  case "$OS_NAME" in
    Darwin)   GPU_BACKEND="metal" ;;
    Linux)    GPU_BACKEND="opencl" ;;
    *)        GPU_BACKEND="opencl" ;;
  esac
fi
echo "GPU backend: $GPU_BACKEND (host: $OS_NAME)"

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

build_with_backend() {
  local backend="$1"
  configure_build "$backend" || return 1
  echo "Building llama-server with $backend backend (this can take several minutes)..."
  JOBS="$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)"
  cmake --build "$SRC/build" -j "$JOBS" --target llama-server || return 1
}

if ! build_with_backend "$GPU_BACKEND"; then
  echo "WARNING: GPU backend '$GPU_BACKEND' failed to build."
  echo "Falling back to a CPU-only build. The app still works on CPU."
  rm -rf "$SRC/build"
  if ! build_with_backend "none"; then
    echo "CPU-only build also failed." >&2
    exit 1
  fi
  GPU_BACKEND="none"
fi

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
