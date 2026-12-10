#!/usr/bin/env bash
# Build a native macOS app and .dmg. Must be run on macOS.
#
#   ./packaging/build-macos.sh              # app bundle + dmg (model downloaded later)
#   ./packaging/build-macos.sh --with-model # copy the GGUF into the app bundle too
#
# Output: dist/Raonix.app and dist/Raonix-<version>.dmg
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This script must run on macOS. Use GitHub Actions or a Mac." >&2
  exit 1
fi

WITH_MODEL=0
[[ "${1:-}" == "--with-model" ]] && WITH_MODEL=1

VERSION="$(python3 - <<'PY'
import re, pathlib
text = pathlib.Path("raonix.py").read_text(encoding="utf-8")
print(re.search(r'APP_VERSION\s*=\s*"([^"]+)"', text).group(1))
PY
)"

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
  echo "Python 3 with Tkinter is required. Install python.org Python or 'brew install python-tk'." >&2
  exit 1
fi
python3 -m pip install --user --upgrade pyinstaller

# --------------------------------------------------------------- app icon ---
ICON="assets/raonix.icns"
if [[ ! -f "$ICON" ]]; then
  ICONSET="build/Raonix.iconset"
  rm -rf "$ICONSET"
  mkdir -p "$ICONSET"
  for size in 16 32 128 256 512; do
    sips -z "$size" "$size" assets/icon.png --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
    double=$((size * 2))
    sips -z "$double" "$double" assets/icon.png --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o "$ICON"
fi

rm -rf build/pyinstaller dist/Raonix.app dist/Raonix-*.dmg
python3 -m PyInstaller \
  --noconfirm --clean --windowed --name Raonix \
  --icon "$ICON" \
  --add-data "assets:assets" \
  --distpath dist --workpath build/pyinstaller \
  raonix.py

# Give the bundled server and dylibs a relative lookup path.
if command -v install_name_tool >/dev/null 2>&1 && [[ -d runtime/bin ]]; then
  for target in runtime/bin/*.dylib runtime/bin/llama-server; do
    [[ -e "$target" ]] || continue
    install_name_tool -add_rpath "@loader_path" "$target" >/dev/null 2>&1 || true
  done
fi

RES="dist/Raonix.app/Contents/Resources"
mkdir -p "$RES"
if [[ -d runtime/bin ]]; then
  cp -a runtime "$RES/runtime"
fi
if [[ "$WITH_MODEL" == "1" ]]; then
  mkdir -p "$RES/models"
  cp -a models/*.gguf "$RES/models/" 2>/dev/null || true
fi

# A tiny first-run downloader note and licenses.
cp README.md LICENSE THIRD_PARTY_NOTICES.md "$RES/" 2>/dev/null || true

codesign --force --deep --sign - "dist/Raonix.app" >/dev/null 2>&1 || true

# A proper drag-to-Applications window.
STAGE="build/dmg"
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -a "dist/Raonix.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"

hdiutil create -volname "Raonix $VERSION" -srcfolder "$STAGE" \
  -ov -format UDZO "dist/Raonix-${VERSION}.dmg"

echo
echo "Built: dist/Raonix.app and dist/Raonix-${VERSION}.dmg"
if [[ "$WITH_MODEL" == "0" ]]; then
  echo "The GGUF is not embedded. On first launch Raonix downloads it to"
  echo "~/Library/Application Support/Raonix/models."
fi
