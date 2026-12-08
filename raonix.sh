#!/usr/bin/env bash
# Launch Raonix from its own folder so bundled assets and runtime resolve.
set -e
cd "$(dirname "$(readlink -f "$0")")" || exit 1
export LD_LIBRARY_PATH="$PWD/runtime/bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec python3 raonix.py "$@"
