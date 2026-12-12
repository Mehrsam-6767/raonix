# -*- coding: utf-8 -*-
"""System tray integration (best-effort, stdlib-first with optional GTK)."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

_tray_thread: threading.Thread | None = None


def tray_available() -> bool:
    if sys.platform.startswith("linux"):
        return bool(shutil_which("python3"))  # always try GTK path
    return sys.platform == "win32" or sys.platform == "darwin"


def shutil_which(name: str) -> str | None:
    for path in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(path) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def start_tray(
    icon_path: Path,
    on_show: Callable[[], None],
    on_quit: Callable[[], None],
    tooltip: str = "Raonix",
) -> bool:
    """Start tray icon in a background thread. Returns True if started."""
    global _tray_thread
    if _tray_thread is not None and _tray_thread.is_alive():
        return True

    if sys.platform.startswith("linux"):
        started = _start_linux(icon_path, on_show, on_quit, tooltip)
        if started:
            return True
    if sys.platform == "win32":
        return _start_windows(icon_path, on_show, on_quit, tooltip)
    return False


def _start_linux(icon_path: Path, on_show, on_quit, tooltip: str) -> bool:
    global _tray_thread
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # type: ignore
    except (ImportError, ValueError):
        return False

    def run():
        try:
            gi.require_version("AyatanaAppIndicator3", "0.1")
            from gi.repository import AyatanaAppIndicator3 as AppIndicator
        except (ImportError, ValueError):
            try:
                gi.require_version("AppIndicator3", "0.1")
                from gi.repository import AppIndicator3 as AppIndicator
            except (ImportError, ValueError):
                return

        indicator = AppIndicator.Indicator.new(
            "raonix",
            str(icon_path) if icon_path.is_file() else "preferences-system",
            AppIndicator.IndicatorCategory.APPLICATION_STATUS,
        )
        indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        indicator.set_title(tooltip)
        menu = Gtk.Menu()
        show_item = Gtk.MenuItem(label="Show Raonix")
        show_item.connect("activate", lambda *_: on_show())
        menu.append(show_item)
        quit_item = Gtk.MenuItem(label="Quit (stops model)")
        quit_item.connect("activate", lambda *_: on_quit())
        menu.append(quit_item)
        menu.show_all()
        indicator.set_menu(menu)
        Gtk.main()

    _tray_thread = threading.Thread(target=run, name="raonix-tray", daemon=True)
    _tray_thread.start()
    return True


def _start_windows(icon_path: Path, on_show, on_quit, tooltip: str) -> bool:
    """Minimal tray via PowerShell NotifyIcon is heavy; use hidden taskbar hint."""
    return False