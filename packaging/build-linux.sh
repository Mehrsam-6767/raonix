#!/usr/bin/env bash
# Build a native Debian/Ubuntu installer for Raonix.
#
#   ./packaging/build-linux.sh              # normal installer (model downloaded on first run)
#   ./packaging/build-linux.sh --with-model # embed the GGUF too (very large .deb)
#
# Output: dist/Raonix-<version>-<arch>.deb
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$ROOT"

WITH_MODEL=0
if [[ "${1:-}" == "--with-model" ]]; then
  WITH_MODEL=1
fi

VERSION="$(python3 - <<'PY'
import re, pathlib
text = pathlib.Path("raonix.py").read_text(encoding="utf-8")
print(re.search(r'APP_VERSION\s*=\s*"([^"]+)"', text).group(1))
PY
)"
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
PKG="raonix"
STAGE="build/linux/${PKG}_${VERSION}_${ARCH}"
DIST="dist"
OUT="${DIST}/Raonix-${VERSION}-${ARCH}.deb"

rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/opt/raonix" "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/512x512/apps" \
         "$STAGE/usr/share/doc/${PKG}" "$DIST"

# ---------------------------------------------------------------- app files --
install -m 0644 raonix.py raonix_rtl.py raonix_sessions.py raonix_agent.py \
  raonix_markdown.py raonix_download.py "$STAGE/opt/raonix/"
install -m 0755 raonix.sh "$STAGE/opt/raonix/raonix.sh"
cp -a assets "$STAGE/opt/raonix/assets"
install -m 0644 README.md LICENSE THIRD_PARTY_NOTICES.md "$STAGE/opt/raonix/"
install -m 0644 README.md "$STAGE/usr/share/doc/${PKG}/README.md"
install -m 0644 LICENSE "$STAGE/usr/share/doc/${PKG}/copyright"

# --------------------------------------------------------------- runtime ----
if [[ -d runtime/bin ]]; then
  mkdir -p "$STAGE/opt/raonix/runtime"
  cp -a runtime/bin "$STAGE/opt/raonix/runtime/bin"
fi

# ----------------------------------------------------------------- model ----
if [[ "$WITH_MODEL" == "1" ]]; then
  mkdir -p "$STAGE/opt/raonix/models"
  shopt -s nullglob
  models=(models/*.gguf)
  shopt -u nullglob
  if (( ${#models[@]} == 0 )); then
    echo "warning: --with-model was given but models/*.gguf was not found." >&2
  else
    echo "Embedding ${models[*]} (~$(du -sh models/*.gguf | awk '{print $1}' | head -1))…"
    cp -a "${models[@]}" "$STAGE/opt/raonix/models/"
  fi
fi

# --------------------------------------------------------------- launcher ---
cat > "$STAGE/usr/bin/raonix" <<'EOF'
#!/bin/sh
exec /opt/raonix/raonix.sh "$@"
EOF
chmod 0755 "$STAGE/usr/bin/raonix"

cat > "$STAGE/usr/share/applications/raonix.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Raonix
GenericName=Local AI Workspace
Comment=Private local chat and agent workspace powered by Raon-1 mini
Exec=/opt/raonix/raonix.sh
Path=/opt/raonix
Icon=/opt/raonix/assets/icon.png
Terminal=false
Categories=Network;Chat;Utility;
Keywords=raonix;raon;ai;chat;agent;llm;local;private;
StartupNotify=true
StartupWMClass=Raonix
EOF
install -m 0644 assets/icon.png "$STAGE/usr/share/icons/hicolor/512x512/apps/raonix.png"

SIZE="$(du -sk "$STAGE/opt" | awk '{print $1}')"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: ${PKG}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${SIZE}
Maintainer: Mehrsam Jafarian <mehrsam.jafarian@icloud.com>
Homepage: https://github.com/Mehrsam-6767/raonix
Depends: python3 (>= 3.10), python3-tk, libc6, libstdc++6, libgomp1, libssl3 | libssl1.1, ocl-icd-libopencl1
Recommends: fonts-noto-core, fonts-noto-mono
Description: Private local AI chat and agent workspace
 Raonix is a polished desktop client for Raon-1 mini. It offers Chat and Work
 modes, a hands-free agent that edits files and runs commands in a workspace,
 saved conversations with AI-generated titles, Markdown rendering, shared
 persistent memory, and Persian/Arabic RTL support. Everything runs locally.
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postinst"

cat > "$STAGE/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postrm"

dpkg-deb --build --root-owner-group "$STAGE" "$OUT"
echo
echo "Built: $OUT"
if [[ "$WITH_MODEL" == "0" ]]; then
  echo "The GGUF is not embedded. Raonix downloads it on first run, or copy it to"
  echo "/opt/raonix/models/ before launching."
fi
