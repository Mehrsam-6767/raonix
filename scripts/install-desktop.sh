#!/usr/bin/env bash
# Install (or refresh) the Raonix desktop and applications-menu shortcuts.
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
APPS="$HOME/.local/share/applications"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"

mkdir -p "$APPS" "$DESKTOP_DIR"

render() {
  cat <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Raonix
GenericName=Local AI Workspace
Comment=Private local chat and work assistant powered by Raon-1 mini
Exec="$ROOT/raonix.sh"
Path=$ROOT
Icon=$ROOT/assets/icon.png
Terminal=false
Categories=Network;Chat;
Keywords=raonix;raon;ai;chat;work;llm;local;private;
StartupNotify=true
StartupWMClass=Raonix
EOF
}

render > "$APPS/raonix.desktop"
chmod +x "$APPS/raonix.desktop"

if [[ -d "$DESKTOP_DIR" ]]; then
  render > "$DESKTOP_DIR/Raonix.desktop"
  chmod +x "$DESKTOP_DIR/Raonix.desktop"
  if command -v gio >/dev/null 2>&1; then
    gio set "$DESKTOP_DIR/Raonix.desktop" metadata::trusted true 2>/dev/null || true
  fi
fi

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS" 2>/dev/null || true
fi

echo "Installed:"
echo "  $APPS/raonix.desktop"
[[ -d "$DESKTOP_DIR" ]] && echo "  $DESKTOP_DIR/Raonix.desktop"
