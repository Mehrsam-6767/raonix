#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Raonix — a private, local desktop client for Raon-1 mini.

Copyright (c) 2026 Mehrsam Jafarian (GitHub: Mehrsam-6767)
SPDX-License-Identifier: MIT

Raonix is an independent project. It is not affiliated with, endorsed by,
or sponsored by KRAFTON, Inc. Raon-1 mini is a model by KRAFTON AI and is
used under its own licence (Apache 2.0).

Raon-1 mini uses the custom `raon1` architecture (hybrid RDA + gated MLA,
Raon-mHC, sparse MoE) and is NOT supported by upstream Ollama, LM Studio or
release builds of llama.cpp. Raonix launches a llama-server built from the
KRAFTON llama.cpp fork (`raon-1-mini` branch), which implements the model and
its reasoning-effort steering, then talks to it over the OpenAI-compatible API.

Run:
    ./raonix.sh

Requirements:
    - Python 3.10+ with tkinter
    - llama-server from https://github.com/krafton-ai/llama.cpp (raon-1-mini branch)
    - a Raon-1 mini GGUF file

The GUI can clone and build the server for you (Settings -> Build server).
"""

from __future__ import annotations

import json
import os
import queue
import random
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import webbrowser
from urllib.parse import urlparse
from collections import deque
from dataclasses import asdict, dataclass, fields
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from raonix_rtl import RTLInput, is_rtl, to_visual
from raonix_sessions import SessionStore, fallback_title, clean_title
from raonix_agent import AgentTools, build_agent_system_prompt, parse_tool_calls, summarize_call
from raonix_markdown import MarkdownView, wrap_bare_code
from raonix_download import AVAILABLE_MODELS, DEFAULT_MODEL, download_model, expected_size_bytes
from raonix_theme import configure_ttk_styles, flat_button_kw, palette as theme_palette, push_palette

APP_NAME = "Raonix"
APP_TITLE = "Raonix"
APP_VERSION = "2.0.0"
APP_TAGLINE = "Your private AI workspace"
COPYRIGHT = "Copyright (c) 2026 Mehrsam Jafarian (GitHub: Mehrsam-6767)"
DISCLAIMER = (
    "Raonix is an independent, unofficial client. It is not affiliated with, "
    "endorsed by, or sponsored by KRAFTON, Inc. Raon-1 mini and Raon are "
    "products of KRAFTON AI."
)
FORK_URL = "https://github.com/krafton-ai/llama.cpp"
FORK_BRANCH = "raon-1-mini"
MODEL_URL = "https://huggingface.co/KRAFTON/Raon-1-mini-gguf"
REASONING_LEVELS = ("none", "low", "medium", "high", "xhigh", "max")
REASONING_LABELS = {
    "none": "None · fastest",
    "low": "Low",
    "medium": "Medium",
    "high": "High · default",
    "xhigh": "XHigh",
    "max": "Max · deepest",
}
REASONING_LABEL_TO_KEY = {label: key for key, label in REASONING_LABELS.items()}
MODE_CHAT = "chat"
MODE_WORK = "work"
MODES = (MODE_CHAT, MODE_WORK)
MODE_LABELS = {
    MODE_CHAT: "Chat",
    MODE_WORK: "Work",
}
MODE_TAGLINES = {
    MODE_CHAT: "Conversation, ideas, and everyday questions.",
    MODE_WORK: "Code, analysis, writing, and planning.",
}
MODE_PROMPTS = {
    MODE_CHAT: (
        "You are Raonix, a friendly, thoughtful local assistant running privately "
        "on the user's computer. Raonix is an independent open-source app; the "
        "underlying model is Raon-1 mini by KRAFTON AI, and Raonix is not "
        "affiliated with KRAFTON. If asked who made Raonix, describe it that way "
        "without naming individuals. Be warm, clear, and concise. Ask a short "
        "clarifying question only when it genuinely helps. Always answer in the "
        "language the user writes in."
    ),
    MODE_WORK: (
        "You are Raonix in Work mode, a focused local assistant for coding, analysis, "
        "writing, and planning. Raonix is an independent open-source app; the "
        "underlying model is Raon-1 mini by KRAFTON AI, and Raonix is not "
        "affiliated with KRAFTON. If asked who made Raonix, describe it that way "
        "without naming individuals. Be precise, practical, and well structured. "
        "Prefer concrete steps, checklists, and code. Avoid unnecessary small "
        "talk. Always answer in the language the user writes in."
    ),
}
EXAMPLES = {
    MODE_CHAT: (
        ("Explain an idea", "Explain quantum entanglement in simple terms."),
        ("Brainstorm with me", "Give me five unusual ideas for a weekend project."),
        ("Tell me something new", "Tell me a surprising fact about the ocean."),
    ),
    MODE_WORK: (
        ("Write Python code", "Write a Python function that retries a network request with exponential backoff."),
        ("Plan a project", "Make a step-by-step plan for launching a small personal website."),
        ("Review this", "Review this plan and list the biggest risks: I will learn Python, build a portfolio, and apply for jobs in 30 days."),
    ),
}

# --- theme (tokens live in raonix_theme.py) ---------------------------------
THEME_DARK = False
SURFACE = "#f6f7fb"
ACCENT_SOFT = "#ccfbf1"
MAGIC = "#7c3aed"
SIDEBAR_SURFACE = "#1a2332"
SIDEBAR_INK = "#f8fafc"
SIDEBAR_MUTED = "#94a3b8"
USER_BUBBLE = "#e6f4f1"
COMPOSER_RING = "#cbd5e1"
READY_OK = "#16a34a"
READY_WAIT = "#d97706"
READY_ERR = "#dc2626"


def _detect_dark() -> bool:
    """Best-effort OS dark-mode detection (no third-party deps)."""
    try:
        if sys.platform.startswith("win"):
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return int(value) == 0
        if sys.platform == "darwin":
            out = subprocess.run(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True, text=True, timeout=3,
            )
            return out.stdout.strip().lower() == "dark"
        out = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            capture_output=True, text=True, timeout=3,
        )
        if "dark" in out.stdout.lower():
            return True
        out = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
            capture_output=True, text=True, timeout=3,
        )
        return "dark" in out.stdout.lower()
    except Exception:
        return False


def apply_theme(theme: str) -> bool:
    """Apply a palette ("system"|"light"|"dark") to the module globals."""
    global BG, CARD, BORDER, INK, MUTED, ACCENT, ACCENT_HOVER, SIDEBAR_BG
    global SURFACE, ACCENT_SOFT, MAGIC, SIDEBAR_SURFACE, SIDEBAR_INK, SIDEBAR_MUTED
    global USER_BUBBLE, COMPOSER_RING, READY_OK, READY_WAIT, READY_ERR, THEME_DARK
    dark = theme == "dark" or (theme == "system" and _detect_dark())
    g = globals()
    push_palette(g, dark)
    return dark


_p0 = theme_palette(False)
BG = _p0["BG"]; CARD = _p0["CARD"]; BORDER = _p0["BORDER"]
INK = _p0["INK"]; MUTED = _p0["MUTED"]; ACCENT = _p0["ACCENT"]
ACCENT_HOVER = _p0["ACCENT_HOVER"]; SIDEBAR_BG = _p0["SIDEBAR_BG"]
SURFACE = _p0["SURFACE"]; ACCENT_SOFT = _p0["ACCENT_SOFT"]; MAGIC = _p0["MAGIC"]
SIDEBAR_SURFACE = _p0["SIDEBAR_SURFACE"]; SIDEBAR_INK = _p0["SIDEBAR_INK"]
SIDEBAR_MUTED = _p0["SIDEBAR_MUTED"]; USER_BUBBLE = _p0["USER_BUBBLE"]
COMPOSER_RING = _p0["COMPOSER_RING"]
READY_OK = _p0["READY_OK"]; READY_WAIT = _p0["READY_WAIT"]; READY_ERR = _p0["READY_ERR"]
DEFAULT_WORKSPACE = Path.home() / "Raonix Workspace"

# Set by save_config() when a write fails; ChatApp surfaces it (never silent).
SAVE_ERROR: dict = {"message": None}


def friendly_error(raw: str) -> tuple[str, str]:
    """Map a raw technical error to (short title, plain-language message).

    The raw text is preserved by callers in the Server log / Details view;
    users see the friendly headline first.
    """
    text = str(raw or "")
    low = text.lower()
    if "checksum mismatch" in low:
        return ("The download didn't verify",
                "The downloaded file didn't match its recorded fingerprint, so Raonix "
                "didn't use it. Your partial download was kept — try again and it "
                "will resume instead of starting over.")
    if "unknown model architecture" in low or "raon1" in low:
        return ("This model needs a different program to run it",
                "The program currently selected can't read this model. Open "
                "Settings → Model & server and choose Build… to install the "
                "supported one, then try again.")
    if "out of memory" in low or "failed to allocate" in low or "cannot allocate" in low:
        return ("Not enough memory",
                "Loading the model ran out of RAM. Close some apps, or lower the "
                "context size in Settings → Advanced and restart the server.")
    if "timed out" in low or "timeout" in low:
        return ("That took too long",
                "The local model didn't respond in time. This usually means it's "
                "busy or still loading — wait a moment and try again.")
    if "connection refused" in low or "urlopen error" in low or "connection reset" in low:
        return ("Couldn't reach the local model",
                "Raonix lost contact with the model program. If it's still "
                "loading, give it a little more time, then try again.")
    if "no .gguf" in low or "model not found" in low or "no gguf" in low:
        return ("No model found yet",
                "Raonix hasn't found the model file. Use “Download model” in the "
                "setup bar, or choose a model file in Settings.")
    if "port" in low and ("in use" in low or "busy" in low or "already" in low):
        return ("That port is busy",
                "Another program is using the connection Raonix wanted. Raonix "
                "will try a nearby free one — if this keeps happening, change "
                "the port in Settings → Model & server.")
    if "permission denied" in low or "errno 13" in low:
        return ("Raonix doesn't have permission",
                "That folder couldn't be read or written. Choose a different "
                "folder, or check its permissions, then try again.")
    if "http 404" in low or "404" in low[:12]:
        return ("Part of the setup wasn't found",
                "A file Raonix tried to fetch from the internet wasn't there. "
                "Check your connection and try again.")
    if "http " in low or "http error" in low:
        return ("The model program returned an error",
                "Something went wrong inside the local model program. You can "
                "retry, or open the Server log from the Server menu for details.")
    return ("Something went wrong",
            "Raonix hit a problem it couldn't finish. Check the Server log "
            "(Server menu) for technical details, then try again.")


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _resource_dir(name: str) -> Path:
    base = _app_dir()
    candidates = [base / name]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(Path(bundle) / name)
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / name)
        if sys.platform == "darwin":
            candidates.append(exe_dir.parent / "Resources" / name)
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return base / name


def _config_dir() -> Path:
    if sys.platform.startswith("win"):
        root = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        return root / "Raonix"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Raonix"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "raonix"


APP_DIR = _app_dir()
ASSETS_DIR = _resource_dir("assets")
MODELS_DIR = _resource_dir("models")
RUNTIME_DIR = _resource_dir("runtime")

CONFIG_DIR = _config_dir()
LEGACY_CONFIG_DIR = CONFIG_DIR.parent / "raon-chat"
CONFIG_PATH = CONFIG_DIR / "config.json"
LEGACY_CONFIG_PATH = LEGACY_CONFIG_DIR / "config.json"
MEMORY_PATH = CONFIG_DIR / "memory.json"


def user_model_dir() -> Path:
    """Return a writable place for downloaded GGUF files."""
    try:
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        probe = MODELS_DIR / ".raonix-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return MODELS_DIR
    except OSError:
        target = CONFIG_DIR / "models"
        target.mkdir(parents=True, exist_ok=True)
        return target
SERVER_BIN_NAME = "llama-server.exe" if os.name == "nt" else "llama-server"
DEFAULT_MODEL_DIR = MODELS_DIR
SERVER_CANDIDATES = (
    RUNTIME_DIR / "bin" / SERVER_BIN_NAME,
    RUNTIME_DIR / "llama.cpp" / "build" / "bin" / SERVER_BIN_NAME,
    Path.home() / "llama.cpp-raon-mini" / "build" / "bin" / SERVER_BIN_NAME,
    Path.home() / "llama.cpp" / "build" / "bin" / SERVER_BIN_NAME,
    Path("/usr/local/bin") / SERVER_BIN_NAME,
)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


@dataclass
class AppConfig:
    model_path: str = ""
    server_bin: str = ""
    host: str = "127.0.0.1"
    port: int = 8099
    ctx_size: int = 64000
    threads: int = 8
    gpu_layers: int = 999
    auto_start: bool = True
    system_prompt: str = ""
    mode: str = "chat"
    reasoning_effort: str = "high"
    temperature: float = 1.0
    top_p: float = 0.95
    top_k: int = 20
    max_tokens: int = 4000
    presence_penalty: float = 1.5
    frequency_penalty: float = 0.0
    repeat_penalty: float = 1.0
    show_reasoning: bool = True
    keep_reasoning_history: bool = False
    auto_memory: bool = True
    reasoning_budget: int = -1
    extra_server_args: str = ""
    window_geometry: str = "1000x700"
    last_session_id: str = ""
    work_agent: bool = False
    agent_allow_shell: bool = True
    workspace_dir: str = ""
    pet_style: str = "classic"
    pet_enabled: bool = False
    theme: str = "system"
    auto_memory_prompted: bool = False
    onboarding_done: bool = False


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def port_in_use(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            return sock.connect_ex((host, port)) == 0
    except OSError:
        return False


def find_free_port(host: str, start: int, limit: int = 30) -> int | None:
    for port in range(start, start + limit):
        if not port_in_use(host, port):
            return port
    return None


def health_check(host: str, port: int, timeout: float = 1.5) -> str:
    """Return 'ok', 'loading', 'other' or 'down' for a llama-server endpoint."""
    url = f"http://{host}:{port}/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            body = resp.read(512).decode("utf-8", "replace")
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                return "other"
            if isinstance(payload, dict) and payload.get("status") == "ok":
                return "ok"
            return "loading"
    except urllib.error.HTTPError as exc:
        if exc.code == 503:
            return "loading"
        return "other"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "down"


def resolve_model(path: str) -> Path | None:
    if path:
        candidate = Path(path).expanduser()
        if candidate.is_file() and candidate.suffix.lower() == ".gguf":
            return candidate
        if candidate.is_dir():
            files = sorted(candidate.glob("*.gguf"))
            if files:
                return max(files, key=lambda p: p.stat().st_size)
    for directory in (
        DEFAULT_MODEL_DIR,
        CONFIG_DIR / "models",
        Path.home() / "models" / "raon-1-mini",
        Path.home() / "models",
        Path.home() / "Downloads",
    ):
        try:
            files = sorted(directory.glob("*.gguf"))
        except OSError:
            continue
        raon = [p for p in files if "raon" in p.name.lower()]
        if raon:
            return max(raon, key=lambda p: p.stat().st_size)
        if files and directory == DEFAULT_MODEL_DIR:
            return max(files, key=lambda p: p.stat().st_size)
    return None


def resolve_server(path: str) -> Path | None:
    if path:
        candidate = Path(path).expanduser()
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    for candidate in SERVER_CANDIDATES:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    found = shutil.which(SERVER_BIN_NAME)
    return Path(found) if found else None


def build_onboarding_steps(model_missing: bool, server_missing: bool) -> list[dict]:
    """Build the first-run tour steps.

    Each step is {"title": str, "lines": [str], "buttons": [(label, action)]}.
    Actions: "next", "skip", "finish", "download_model", "open_settings".
    """
    steps: list[dict] = []
    steps.append({
        "title": "Welcome to Raonix 2",
        "lines": [
            "A polished, familiar chat workspace that runs entirely on your computer.",
            "No account, no cloud, and nothing leaves your machine unless you choose to export it.",
            "Chat and Work share one memory — switch modes any time.",
        ],
        "buttons": [("Next", "next")],
    })
    if model_missing:
        steps.append({
            "title": "Get the model",
            "lines": [
                "The first chat needs the Raon-1 mini model (about 16 GB).",
                "Download it once - it stays on this computer.",
            ],
            "buttons": [("Skip", "skip"), ("Next", "next"), ("Download model", "download_model")],
        })
    elif server_missing:
        steps.append({
            "title": "Get the program",
            "lines": [
                "The model is here, but the program that runs it isn't.",
                "Open Settings -> Model & server -> Build... to install it.",
            ],
            "buttons": [("Skip", "skip"), ("Next", "next"), ("Open Settings", "open_settings")],
        })
    else:
        steps.append({
            "title": "Model ready",
            "lines": [
                "Your model and the program that runs it are ready.",
                "Raonix starts it for you.",
            ],
            "buttons": [("Next", "next")],
        })
    steps.append({
        "title": "Chat and Work",
        "lines": [
            "Chat: conversation, ideas, everyday questions.",
            "Work: code, analysis, writing and planning.",
            "Both share one memory. Switch modes any time; if the chat already has messages, Raonix asks whether to continue it in the new mode.",
        ],
        "buttons": [("Next", "next")],
    })
    steps.append({
        "title": "Everyday tips",
        "lines": [
            "Try: the example chips under the message box.",
            "Reasoning (None ... Max) controls how long Raonix thinks before answering.",
            "Right-click a reply to Copy, Retry, or Remember selection.",
            "Letting Raonix use tools (Work mode) is off by default and asks before every change.",
        ],
        "buttons": [("Next", "next")],
    })
    steps.append({
        "title": "You're all set",
        "lines": ["The first-run tour is over. Raonix will not ask again."],
        "buttons": [("Start", "finish")],
    })
    return steps


def load_config() -> AppConfig:
    cfg = AppConfig()
    source = CONFIG_PATH
    if not source.exists() and LEGACY_CONFIG_PATH.exists():
        source = LEGACY_CONFIG_PATH
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cfg
    if not isinstance(raw, dict):
        return cfg
    known = {f.name for f in fields(AppConfig)}
    for key, value in raw.items():
        if key in known:
            setattr(cfg, key, value)
    if cfg.reasoning_effort not in REASONING_LEVELS:
        cfg.reasoning_effort = "high"
    if cfg.mode not in MODE_LABELS:
        cfg.mode = MODE_CHAT
    if not isinstance(cfg.auto_memory, bool):
        cfg.auto_memory = True
    if getattr(cfg, "theme", "system") not in ("system", "light", "dark"):
        cfg.theme = "system"
    for flag in ("work_agent", "agent_allow_shell", "pet_enabled", "auto_memory_prompted"):
        if not isinstance(getattr(cfg, flag, True), bool):
            setattr(cfg, flag, flag == "agent_allow_shell")
    # Older installs pointed at files outside the project. Let the resolver
    # find the bundled model and runtime instead.
    home = str(Path.home())
    if cfg.model_path.startswith(home + "/models/"):
        cfg.model_path = ""
    if cfg.server_bin.startswith(home + "/llama.cpp"):
        cfg.server_bin = ""
    if source != CONFIG_PATH:
        save_config(cfg)
    return cfg


def save_config(cfg: AppConfig) -> bool:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
        return True
    except OSError as exc:
        SAVE_ERROR["message"] = f"Raonix couldn't save your settings ({exc})."
        return False


MEMORY_MARKERS = re.compile(
    r"\b("
    r"my name is|call me|"
    r"i(?:'m| am) (?:a|an|from|based in)|"
    r"i work|i study|i live|"
    r"i prefer|i like|i love|i hate|i dislike|i use|"
    r"i usually|i always|i never|"
    r"my favou?rite|my birthday|my timezone|my pronouns|my email|"
    r"remember|note that|keep in mind"
    r")\b",
    re.IGNORECASE,
)

# Persian/Farsi equivalents of the markers above. Persian has no letter case,
# so these are matched as-is.
PERSIAN_MEMORY_MARKERS = re.compile(
    r"(?:"
    r"نام من|اسم من|"
    r"من\s+.{0,24}\s+هستم|"
    r"من\s+(?:اهل|ساکن|دانشجو|دانش‌آموز|معلم|برنامه‌نویس|طراح|مهندس)|"
    r"من\s+(?:دوست\s+دارم|عاشق|متنفرم|خیلی\s+دوست\s+دارم)|"
    r"من\s+(?:کار\s+می‌کنم|درس\s+می‌خوانم|زندگی\s+می‌کنم)|"
    r"من\s+(?:معمولاً|همیشه|هیچ‌وقت|بیشتر)|"
    r"من\s+ترجیح\s+می‌دهم|علاقه‌مندم\s+به|"
    r"به\s+یاد\s+داشته\s+باش|یادت\s+باش(?:ه|د)|در\s+نظر\s+داشته\s+باش|"
    r"ایمیل\s+من|تاریخ\s+تولد\s+من|منطقهٔ?\s+زمانی\s+من|"
    r"اسمم|نامم"
    r")"
)

# Persian question words. Questions should not be stored as durable facts.
PERSIAN_QUESTION = re.compile(
    r"(?:چیست|چیه|کیست|کیه|کجا|چطور|چگونه|چرا|آیا|چند|کدام|چه\s)"
)


def clean_memory(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'")
    text = re.sub(r"\s+", " ", text).strip().strip("\"'“”‘’")
    text = text.rstrip(" ,;:،؛")
    text = re.sub(r"^(please\s+|kindly\s+)", "", text, flags=re.IGNORECASE)
    text = re.sub(
        r"^(remember\s+that\s+|remember\s+|note\s+that\s+|"
        r"keep\s+in\s+mind\s+(?:that\s+)?)",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"^(?:به\s+یاد\s+داشته\s+باش\s+(?:که\s+)?|"
        r"یادت\s+باش(?:ه|د)\s+(?:که\s+)?|"
        r"در\s+نظر\s+داشته\s+باش\s+(?:که\s+)?)",
        "",
        text,
    )
    if not text:
        return ""
    if len(text) > 240:
        text = text[:240].rsplit(" ", 1)[0].rstrip(" ,;:،؛") + "."
    text = text[0].upper() + text[1:]
    if text[-1] not in ".!?؟":
        text += "."
    return text


def extract_memories(text: str) -> list[str]:
    """Pull durable, first-person facts out of a user message."""
    text = text.replace("’", "'").replace("‘", "'")
    facts: list[str] = []
    seen: set[str] = set()
    for sentence in re.split(r"(?<=[.!?؟])\s+|\n+", text.strip()):
        sentence = sentence.strip()
        if not 8 <= len(sentence) <= 260:
            continue
        if "?" in sentence or "؟" in sentence:
            continue
        if PERSIAN_QUESTION.search(sentence):
            continue
        if re.match(r"remember\s+to\b", sentence, flags=re.IGNORECASE):
            continue
        if not (
            MEMORY_MARKERS.search(sentence)
            or PERSIAN_MEMORY_MARKERS.search(sentence)
        ):
            continue
        fact = clean_memory(sentence)
        norm = fact.casefold().strip(".!? ")
        if len(fact) < 8 or norm in seen:
            continue
        seen.add(norm)
        facts.append(fact)
        if len(facts) >= 3:
            break
    return facts


class MemoryStore:
    """Persistent facts shared by Chat and Work modes."""

    MAX_ENTRIES = 200

    def __init__(self, path: Path = MEMORY_PATH) -> None:
        self.path = path
        self.entries: list[dict] = []
        self.load()

    @staticmethod
    def _norm(text: str) -> str:
        normalized = unicodedata.normalize("NFKC", text).casefold()
        return re.sub(r"[\W_]+", " ", normalized, flags=re.UNICODE).strip()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        items = raw.get("entries") if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            return
        seen: set[str] = set()
        for item in items:
            if isinstance(item, str):
                text, source, mode, created = item, "manual", MODE_CHAT, ""
            elif isinstance(item, dict):
                text = str(item.get("text", ""))
                source = str(item.get("source", "manual"))
                mode = str(item.get("mode", MODE_CHAT))
                created = str(item.get("created", ""))
            else:
                continue
            fact = clean_memory(text)
            norm = self._norm(fact)
            if len(fact) < 8 or norm in seen:
                continue
            seen.add(norm)
            self.entries.append({
                "text": fact,
                "source": source,
                "mode": mode if mode in MODE_LABELS else MODE_CHAT,
                "created": created,
            })
        self.entries = self.entries[-self.MAX_ENTRIES:]

    def save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "entries": self.entries}
            self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return True
        except OSError as exc:
            SAVE_ERROR["message"] = f"Raonix couldn't save your memory ({exc})."
            return False

    def has(self, text: str) -> bool:
        norm = self._norm(text)
        return any(self._norm(entry["text"]) == norm for entry in self.entries)

    def add(self, text: str, source: str = "manual", mode: str = MODE_CHAT) -> bool:
        fact = clean_memory(text)
        if len(fact) < 8 or len(fact) > 240 or self.has(fact):
            return False
        self.entries.append({
            "text": fact,
            "source": source,
            "mode": mode if mode in MODE_LABELS else MODE_CHAT,
            "created": time.strftime("%Y-%m-%d"),
        })
        if len(self.entries) > self.MAX_ENTRIES:
            self.entries = self.entries[-self.MAX_ENTRIES:]
        self.save()
        return True

    def remove(self, indices: list[int]) -> None:
        for index in sorted(set(indices), reverse=True):
            if 0 <= index < len(self.entries):
                self.entries.pop(index)
        self.save()

    def clear(self) -> None:
        self.entries.clear()
        self.save()

    def count(self) -> int:
        return len(self.entries)

    def observe(self, text: str, mode: str) -> list[str]:
        new_facts: list[str] = []
        for fact in extract_memories(text):
            if self.add(fact, source="auto", mode=mode):
                new_facts.append(fact)
        return new_facts

    def prompt_block(self, limit: int = 60, max_chars: int = 4000) -> str:
        if not self.entries:
            return ""
        lines: list[str] = []
        used = 0
        for entry in reversed(self.entries):
            line = f"- {entry['text']}"
            if used + len(line) > max_chars:
                break
            lines.append(line)
            used += len(line) + 1
            if len(lines) >= limit:
                break
        lines.reverse()
        return "\n".join(lines)


# ----------------------------------------------------------- work pet -----

PET_STYLES = {
    "classic": {"head": "#0f766e", "ear": "#0d5c55", "eye": "#ffffff", "pupil": "#0f766e",
                "mouth": "#ffffff", "body": "#0f766e", "accent": "#14b8a6"},
    "neon": {"head": "#7c3aed", "ear": "#5b21b6", "eye": "#ffffff", "pupil": "#7c3aed",
             "mouth": "#ffffff", "body": "#7c3aed", "accent": "#a855f7"},
    "retro": {"head": "#d97706", "ear": "#b45309", "eye": "#ffffff", "pupil": "#d97706",
              "mouth": "#ffffff", "body": "#d97706", "accent": "#f59e0b"},
    "minimal": {"head": "#64748b", "ear": "#475569", "eye": "#ffffff", "pupil": "#64748b",
                "mouth": "#ffffff", "body": "#64748b", "accent": "#94a3b8"},
}
PET_STYLE_NAMES = ("Classic", "Neon", "Retro", "Minimal")


class PetCanvas(tk.Canvas):
    """A tiny animated pet that keeps you company in Work mode.

    Click it to cycle through iconic styles. Its eyes blink, look around
    and react while Raonix is thinking.
    """

    def __init__(self, parent, style="classic", size=108, bg=SIDEBAR_BG,
                 on_style_change=None, **kwargs):
        super().__init__(parent, width=size, height=size, highlightthickness=0,
                         bg=bg, **kwargs)
        self.size = size
        self.style_key = style
        self.style = PET_STYLES.get(style, PET_STYLES["classic"])
        self.generating = False
        self.eye_open = True
        self.pupil_dx = 0
        self.pupil_dy = 0
        self.cx = size / 2
        self.cy = size / 2 + 2
        self.head_r = size * 0.34
        self._ids = {}
        self.blink_job = None
        self.look_job = None
        self.on_style_change = on_style_change
        self.bind("<Button-1>", lambda _e: self.cycle_style())
        self._draw()
        self._schedule_blink()
        self._schedule_look()

    # ---- drawing -------------------------------------------------------
    def _colors(self):
        return self.style

    def _clear(self):
        self.delete("all")
        self._ids = {}

    def _draw(self):
        c = self._colors()
        s = self.size
        self._clear()
        # body
        self._ids["body"] = self.create_oval(
            s * 0.30, s * 0.62, s * 0.70, s * 0.94,
            fill=c["body"], outline="",
        )
        # head
        self._ids["head"] = self.create_oval(
            self.cx - self.head_r, self.cy - self.head_r,
            self.cx + self.head_r, self.cy + self.head_r,
            fill=c["head"], outline="",
        )
        # ears
        ear = self.head_r * 0.55
        self.create_polygon(
            self.cx - self.head_r * 0.9, self.cy - self.head_r * 0.55,
            self.cx - self.head_r * 0.25, self.cy - self.head_r * 1.05,
            self.cx - self.head_r * 0.05, self.cy - self.head_r * 0.5,
            fill=c["ear"], outline="",
        )
        self.create_polygon(
            self.cx + self.head_r * 0.9, self.cy - self.head_r * 0.55,
            self.cx + self.head_r * 0.25, self.cy - self.head_r * 1.05,
            self.cx + self.head_r * 0.05, self.cy - self.head_r * 0.5,
            fill=c["ear"], outline="",
        )
        # eyes (white)
        ex = self.head_r * 0.42
        ey = self.cy - self.head_r * 0.18
        er = self.head_r * 0.17
        self._ids["eye_l"] = self.create_oval(
            self.cx - ex - er, ey - er, self.cx - ex + er, ey + er,
            fill=c["eye"], outline="",
        )
        self._ids["eye_r"] = self.create_oval(
            self.cx + ex - er, ey - er, self.cx + ex + er, ey + er,
            fill=c["eye"], outline="",
        )
        # pupils
        pr = er * 0.5
        self._ids["pupil_l"] = self.create_oval(
            self.cx - ex - pr + self.pupil_dx, ey - pr + self.pupil_dy,
            self.cx - ex + pr + self.pupil_dx, ey + pr + self.pupil_dy,
            fill=c["pupil"], outline="",
        )
        self._ids["pupil_r"] = self.create_oval(
            self.cx + ex - pr + self.pupil_dx, ey - pr + self.pupil_dy,
            self.cx + ex + pr + self.pupil_dx, ey + pr + self.pupil_dy,
            fill=c["pupil"], outline="",
        )
        # mouth
        self._ids["mouth"] = self.create_arc(
            self.cx - er * 0.9, ey + er * 0.5,
            self.cx + er * 0.9, ey + er * 1.35,
            start=200, extent=140, style="arc",
            width=max(2, int(s * 0.03)), outline=c["mouth"],
        )
        # accent shine on head
        self.create_oval(
            self.cx - self.head_r * 0.35, self.cy - self.head_r * 0.65,
            self.cx - self.head_r * 0.12, self.cy - self.head_r * 0.42,
            fill=c["accent"], outline="",
        )

    def _move_pupils(self, dx, dy):
        self.pupil_dx = dx
        self.pupil_dy = dy
        pr = self.head_r * 0.17 * 0.5
        ex = self.head_r * 0.42
        ey = self.cy - self.head_r * 0.18
        for side in ("l", "r"):
            sign = -1 if side == "l" else 1
            ox = self.cx - sign * ex
            self.coords(f"pupil_{side}",
                        ox - pr + self.pupil_dx, ey - pr + self.pupil_dy,
                        ox + pr + self.pupil_dx, ey + pr + self.pupil_dy)

    # ---- animation -----------------------------------------------------
    def _schedule_blink(self):
        if self.blink_job is not None:
            self.after_cancel(self.blink_job)
        delay = 3000 if self.generating else 2400
        self.blink_job = self.after(delay, self._blink)

    def _blink(self):
        self.blink_job = None
        if not self.winfo_exists():
            return
        self.eye_open = False
        self._redraw_eyes(closed=True)
        self.after(150, self._open_eyes)

    def _open_eyes(self):
        self.eye_open = True
        self._redraw_eyes(closed=False)
        self._schedule_blink()

    def _redraw_eyes(self, closed=False):
        c = self._colors()
        s = self.size
        ex = self.head_r * 0.42
        ey = self.cy - self.head_r * 0.18
        er = self.head_r * 0.17
        for side, sign in (("l", -1), ("r", 1)):
            ox = self.cx + sign * ex
            if closed:
                self.coords(f"eye_{side}",
                            ox - er, ey - 2, ox + er, ey + 2)
                self.itemconfigure(f"eye_{side}", fill=c["head"])
            else:
                self.coords(f"eye_{side}",
                            ox - er, ey - er, ox + er, ey + er)
                self.itemconfigure(f"eye_{side}", fill=c["eye"])

    def _schedule_look(self):
        if self.look_job is not None:
            self.after_cancel(self.look_job)
        delay = 900 if self.generating else 1700
        self.look_job = self.after(delay, self._look)

    def _look(self):
        self.look_job = None
        if not self.winfo_exists():
            return
        import random as _r
        dx = _r.uniform(-6, 6)
        dy = _r.uniform(-3, 3)
        self._move_pupils(dx, dy)
        self._schedule_look()

    def set_generating(self, value: bool):
        if self.generating == value:
            return
        self.generating = value
        c = self._colors()
        self.itemconfigure("mouth", outline=c["mouth"])
        if value:
            self._move_pupils(0, -2)
            self._redraw_eyes(closed=False)
            self.itemconfigure("mouth", outline=c["accent"], width=3)
        else:
            self._move_pupils(0, 0)
            self.itemconfigure("mouth", width=max(2, int(self.size * 0.03)))
        self._schedule_blink()
        self._schedule_look()

    def cycle_style(self):
        keys = list(PET_STYLES.keys())
        idx = keys.index(self.style_key) if self.style_key in keys else 0
        nxt = keys[(idx + 1) % len(keys)]
        self.style_key = nxt
        self.style = PET_STYLES[nxt]
        self._draw()
        if self.on_style_change is not None:
            self.on_style_change()


class ChatApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.config = load_config()
        self.first_run = not getattr(self.config, "onboarding_done", False)
        self.q: queue.Queue = queue.Queue()
        self.memory = MemoryStore()
        self.sessions = SessionStore()
        last_id = getattr(self.config, "last_session_id", "") or ""
        session = self.sessions.load(last_id) if last_id else None
        if session is None:
            session = self.sessions.create(self.config.mode)
        self.session = session
        self.config.mode = session.mode if session.mode in MODES else MODE_CHAT
        self.history: list[dict] = session.messages
        self.histories: dict[str, list[dict]] = {self.config.mode: self.history}
        self._session_new_memories: list[str] = []
        self._title_pending: set[str] = set()
        self._tool_log: list[tuple[str, str]] = []
        self._approvals: dict[str, threading.Event] = {}
        self._approval_results: dict[str, bool] = {}
        self._gen_started_at: float | None = None
        self._gen_status_base = ""
        self._last_elapsed_shown = -1
        self._notice_action = None
        self._download_window = None
        self._download_cancel: threading.Event | None = None
        self._server_busy = False
        self._sidebar_collapsed = False
        self._hint_visible = True
        self.agent_tools = AgentTools(self._workspace_path(), approver=self._request_agent_approval)
        self.generating = False
        self.stop_requested = threading.Event()
        self._resp_lock = threading.Lock()
        self._active_resp = None
        self._stream = self._blank_stream()
        self._stream_dirty = False
        self.server_proc: subprocess.Popen | None = None
        self.server_ready = False
        self.server_owned = False
        self._want_server = False
        self._pending_new_chat = False
        self._shutdown = False
        self._stopping = False
        self.server_log: deque[str] = deque(maxlen=4000)
        self.last_server_error: str | None = None
        self.gpu_backend: str | None = None
        self.log_window: tk.Toplevel | None = None
        self.memory_window: tk.Toplevel | None = None
        self.onboarding_win: tk.Toplevel | None = None
        self.log_text: tk.Text | None = None
        self.building = False
        self._build_proc: subprocess.Popen | None = None
        self._build_ui()
        if self.first_run:
            self.root.after(900, self._maybe_show_onboarding)
        self._refresh_paths()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(60, self._pump)
        self.root.after(450, self._autostart)

    # ---------------------------------------------------------------- UI ----

    def _build_ui(self) -> None:
        self.root.title(APP_TITLE)
        self.root.configure(bg=BG)
        geometry = self.config.window_geometry or "1180x840"
        match = re.match(r"(\d+)x(\d+)", str(geometry))
        if match:
            screen_w = self.root.winfo_screenwidth()
            screen_h = self.root.winfo_screenheight()
            width = min(int(match.group(1)), max(760, screen_w - 60))
            height = min(int(match.group(2)), max(560, screen_h - 90))
            geometry = f"{width}x{height}"
        self.root.geometry(geometry)
        self.root.minsize(760, 560)
        family = tkfont.nametofont("TkDefaultFont").actual("family")
        mono = tkfont.nametofont("TkFixedFont").actual("family")
        self.ui_font = family
        self.mono_font = mono
        self._load_icons()
        self._palette = theme_palette(THEME_DARK)

        style = ttk.Style(self.root)
        configure_ttk_styles(style, family, self._palette)

        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="New chat", accelerator="Ctrl+N", command=self.new_chat)
        file_menu.add_command(label="Export chat…", command=self.export_chat)
        file_menu.add_command(label="Memory & privacy…", command=self.show_memory)
        file_menu.add_separator()
        file_menu.add_command(label="Quit", command=self.on_close)
        menubar.add_cascade(label="File", menu=file_menu)
        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Undo", accelerator="Ctrl+Z", command=self._edit_undo)
        edit_menu.add_command(label="Redo", accelerator="Ctrl+Y", command=self._edit_redo)
        edit_menu.add_separator()
        edit_menu.add_command(label="Cut", accelerator="Ctrl+X", command=self._edit_cut)
        edit_menu.add_command(label="Copy", accelerator="Ctrl+C", command=self._edit_copy)
        edit_menu.add_command(label="Paste", accelerator="Ctrl+V", command=self._edit_paste)
        edit_menu.add_command(label="Select all", accelerator="Ctrl+A", command=self._edit_select_all)
        menubar.add_cascade(label="Edit", menu=edit_menu)
        server_menu = tk.Menu(menubar, tearoff=0)
        server_menu.add_command(label="Start or stop the local model", command=self.toggle_server)
        server_menu.add_command(label="Restart local model", command=self.restart_server)
        server_menu.add_command(label="Model activity log", command=self.show_log)
        menubar.add_cascade(label="Server", menu=server_menu)
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Setup & help", command=self.show_help)
        help_menu.add_command(label="Guided tour", command=self.show_guided_tour)
        help_menu.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.root.config(menu=menubar)
        self.root.bind("<Control-n>", lambda _e: self.new_chat())

        self.shell = tk.Frame(self.root, bg=BG)
        self.shell.pack(fill="both", expand=True)
        self._build_sidebar()

        main = tk.Frame(self.shell, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.main = main

        # ------------------------------------------------------------ top ----
        header = tk.Frame(main, bg=BG)
        header.pack(fill="x", padx=24, pady=(14, 4))
        self.sidebar_toggle_btn = tk.Button(
            header, text="☰", command=self._toggle_sidebar,
            **flat_button_kw(self._palette, bg_key="BG", fg_key="MUTED", hover_key="SURFACE", family=family, size=13),
            padx=8, pady=2,
        )
        self.sidebar_toggle_btn.pack(side="left", padx=(0, 8))
        left = tk.Frame(header, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        self.model_var = tk.StringVar(value="")
        self.title_var = tk.StringVar(value=getattr(self.session, "title", "") or "New chat")
        tk.Label(
            left, textvariable=self.title_var, bg=BG, fg=INK,
            font=(family, 15, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left, text=APP_TAGLINE, bg=BG, fg=MUTED, font=(family, 9),
        ).pack(anchor="w", pady=(1, 0))
        self.status_pill = tk.Frame(header, bg=ACCENT_SOFT, highlightthickness=0)
        self.status_pill.pack(side="right", padx=(8, 0))
        status_row = tk.Frame(self.status_pill, bg=ACCENT_SOFT)
        status_row.pack(padx=10, pady=5)
        self.dot = tk.Label(status_row, text="●", bg=ACCENT_SOFT, fg=MUTED, font=(family, 8))
        self.dot.pack(side="left")
        self.server_state_var = tk.StringVar(value="Not ready")
        tk.Label(
            status_row, textvariable=self.server_state_var, bg=ACCENT_SOFT, fg=INK,
            font=(family, 9, "bold"),
        ).pack(side="left", padx=(5, 0))
        self.server_detail_var = tk.StringVar(value="")
        self.gpu_var = tk.StringVar(value="")
        # Compatibility handles (unpacked): state code updates these labels,
        # but the setup bar and Server menu own the actual controls now.
        self.start_btn = ttk.Button(header, text="Start server", command=self.toggle_server, style="Soft.TButton")
        self.download_btn = ttk.Button(header, text="Download model", command=self.download_model, style="Soft.TButton")

        # ------------------------------------------------------- controls -----
        self.controls = tk.Frame(main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        self.controls.pack(fill="x", padx=24, pady=(6, 10))
        inner = tk.Frame(self.controls, bg=SURFACE)
        inner.pack(fill="x", padx=14, pady=10)

        tk.Label(
            inner, text="Mode", bg=SURFACE, fg=MUTED, font=(family, 9, "bold"),
        ).pack(side="left", padx=(0, 8))
        self.mode_frame = tk.Frame(inner, bg=BORDER, highlightthickness=0)
        self.mode_frame.pack(side="left")
        self.mode_buttons: dict[str, tk.Button] = {}
        for key in MODES:
            button = tk.Button(
                self.mode_frame, text=MODE_LABELS[key],
                command=lambda k=key: self.set_mode(k),
                relief="flat", bd=0, padx=22, pady=6, cursor="hand2",
                font=(family, 9, "bold"), highlightthickness=0,
            )
            button.pack(side="left", padx=1, pady=1)
            self.mode_buttons[key] = button
        self._update_mode_buttons()

        tk.Label(inner, text="Reasoning", bg=SURFACE, fg=MUTED,
                 font=(family, 9, "bold")).pack(side="left", padx=(20, 6))
        self.effort_var = tk.StringVar(
            value=REASONING_LABELS.get(self.config.reasoning_effort, REASONING_LABELS["high"])
        )
        self.effort_combo = ttk.Combobox(
            inner, textvariable=self.effort_var,
            values=[REASONING_LABELS[key] for key in REASONING_LEVELS],
            state="readonly", width=15,
        )
        self.effort_combo.pack(side="left")
        self.effort_var.trace_add("write", lambda *_: self._on_gen_setting())

        self.show_reasoning_var = tk.BooleanVar(value=self.config.show_reasoning)
        self.show_reasoning_check = ttk.Checkbutton(
            inner, text="Show thinking", variable=self.show_reasoning_var,
            command=self._on_toggle_reasoning,
        )
        self.show_reasoning_check.pack(side="left", padx=(16, 0))

        self.mode_hint_var = tk.StringVar(
            value=MODE_TAGLINES.get(self.config.mode, MODE_TAGLINES[MODE_CHAT])
        )
        self.mode_hint_label = tk.Label(
            inner, textvariable=self.mode_hint_var, bg=SURFACE, fg=MUTED, font=(family, 9),
        )
        self.mode_hint_label.pack(side="right")

        # ----------------------------------------------------------- chat -----
        body = tk.Frame(main, bg=BG)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        chat_card = tk.Frame(body, bg=CARD, highlightbackground=COMPOSER_RING, highlightthickness=1)
        chat_card.grid(row=0, column=0, sticky="nsew")
        chat_card.rowconfigure(0, weight=1)
        chat_card.columnconfigure(0, weight=1)
        self.chat = tk.Text(
            chat_card, wrap="word", state="disabled", padx=26, pady=18,
            relief="flat", borderwidth=0, highlightthickness=0,
            bg=CARD, fg=INK, font=(family, 11), spacing1=2, spacing3=3,
            selectbackground="#bfdbfe", insertwidth=0,
        )
        self.chat.grid(row=0, column=0, sticky="nsew")
        chat_scroll = ttk.Scrollbar(chat_card, orient="vertical", command=self.chat.yview)
        chat_scroll.grid(row=0, column=1, sticky="ns")
        self.chat.configure(yscrollcommand=chat_scroll.set)

        self.chat.tag_configure(
            "welcome_hero", foreground=INK, font=(family, 26, "bold"),
            spacing1=28, spacing3=10, justify="center",
        )
        self.chat.tag_configure(
            "welcome_magic", foreground=MAGIC, font=(family, 10, "bold"),
            spacing1=8, spacing3=6, justify="center",
        )
        self.chat.tag_configure("welcome_title", foreground=INK, font=(family, 21, "bold"), spacing1=20, spacing3=6)
        self.chat.tag_configure("welcome_sub", foreground=ACCENT, font=(family, 10, "bold"), spacing1=14, spacing3=2)
        self.chat.tag_configure(
            "welcome", foreground=MUTED, font=(family, 10), spacing3=3,
            lmargin1=8, lmargin2=8, justify="center",
        )
        self.chat.tag_configure("user_name", foreground=ACCENT, font=(family, 10, "bold"), spacing1=14)
        self.chat.tag_configure(
            "user", foreground=INK, font=(family, 11), spacing3=6,
            lmargin1=14, lmargin2=14, background=USER_BUBBLE,
        )
        self.chat.tag_configure("assistant_name", foreground=ACCENT, font=(family, 10, "bold"), spacing1=14)
        self.chat.tag_configure("assistant", foreground=INK, font=(family, 11), spacing3=4, lmargin1=4, lmargin2=4)
        self.chat.tag_configure("reasoning_label", foreground=MUTED, font=(family, 9, "italic"), spacing1=6)
        self.chat.tag_configure("reasoning", foreground=MUTED, font=(family, 10, "italic"), lmargin1=20, lmargin2=20, spacing3=4)
        self.chat.tag_configure("meta", foreground=MUTED, font=(family, 9), spacing3=10)
        self.chat.tag_configure("msg_time", foreground=MUTED, font=(family, 9), spacing1=14)
        self.chat.tag_configure("msg_action", foreground=ACCENT, font=(family, 9, "bold"),
                                spacing1=2, spacing3=8, underline=True)
        self.chat.tag_configure("error", foreground="#f87171" if THEME_DARK else "#b91c1c", font=(family, 10, "bold"), spacing1=6, spacing3=6)
        self.chat.tag_configure("code", font=(mono, 10), background=BORDER, lmargin1=10, lmargin2=10)
        self.chat.tag_configure("rtl", justify="right", rmargin=10)
        self.chat.tag_configure("tool", foreground="#92400e", background="#fffbeb",
                                font=(family, 9), lmargin1=8, lmargin2=8, spacing1=3, spacing3=3)
        self.chat.tag_configure("tool_ok", foreground="#166534", background="#f0fdf4",
                                font=(family, 9), lmargin1=8, lmargin2=8, spacing1=3, spacing3=3)
        self.chat.tag_configure("tool_err", foreground="#b91c1c", background="#fef2f2",
                                font=(family, 9), lmargin1=8, lmargin2=8, spacing1=3, spacing3=3)

        from raonix_markdown import MarkdownView
        self._msg_actions: list[tuple[str, str, str, int]] = []
        self.md = MarkdownView(
            self.chat, family=family, mono=mono, ink=INK, muted=MUTED,
            accent=ACCENT, card=CARD, border=BORDER, dark=THEME_DARK,
        )
        self.md.configure_tags()

        self.chat_menu = tk.Menu(self.chat, tearoff=0)
        self.chat_menu.add_command(label="Copy", command=self._copy_chat_selection)
        self.chat_menu.add_command(label="Select all", command=lambda: self.chat.tag_add("sel", "1.0", "end"))
        self.chat_menu.add_separator()
        self.chat_menu.add_command(label="Remember selection", command=self._remember_selection)
        self.chat.bind("<Button-3>", self._show_chat_menu)
        self.chat.bind("<Control-c>", self._copy_chat_selection)
        self.chat.bind("<Button-1>", self._on_chat_click)
        self.chat.bind("<Motion>", self._on_chat_motion)

        # ------------------------------------------------------- composer -----
        self.examples_bar = tk.Frame(main, bg=BG)
        self._build_examples()

        self.agent_bar = tk.Frame(main, bg=BG)
        self.agent_var = tk.BooleanVar(value=getattr(self.config, "work_agent", False))
        self.agent_check = tk.Checkbutton(
            self.agent_bar, text="Let Raonix use tools in the workspace · asks before every change",
            variable=self.agent_var, command=self._on_toggle_agent,
            bg=BG, fg=INK, activebackground=BG, selectcolor=CARD,
            font=(family, 10), anchor="w", bd=0, highlightthickness=0,
        )
        self.agent_check.pack(side="left")
        self.workspace_btn = tk.Button(
            self.agent_bar, text="", command=self.choose_workspace,
            bg=BG, fg=ACCENT, activebackground=BG, relief="flat", bd=0,
            cursor="hand2", font=(family, 9, "underline"),
        )
        self.workspace_btn.pack(side="left", padx=(10, 0))

        self.input_frame = tk.Frame(main, bg=BG)
        self.input_frame.columnconfigure(0, weight=1)
        input_card = tk.Frame(
            self.input_frame, bg=CARD,
            highlightbackground=COMPOSER_RING, highlightthickness=2,
        )
        input_card.grid(row=0, column=0, sticky="nsew")
        input_card.columnconfigure(0, weight=1)
        self._composer_card = input_card
        self.input = tk.Text(
            input_card, height=4, wrap="word", font=(family, 11), undo=True,
            relief="flat", borderwidth=0, highlightthickness=0,
            bg=CARD, fg=INK, insertbackground=ACCENT, padx=18, pady=14,
        )
        self.input.grid(row=0, column=0, sticky="nsew")
        self.input.bind("<FocusIn>", lambda _e: input_card.configure(highlightbackground=ACCENT))
        self.input.bind("<FocusOut>", lambda _e: input_card.configure(highlightbackground=COMPOSER_RING))
        self.input_editor = RTLInput(self.input, self.send, placeholder="Ask Raonix anything…")
        # Send/Stop live inside the composer card (the pattern every chat app
        # uses); Stop only appears while a reply is generating.
        buttons = tk.Frame(input_card, bg=CARD)
        buttons.grid(row=0, column=1, sticky="se", padx=(0, 8), pady=(0, 8))
        self.send_btn = ttk.Button(buttons, text="Send  ✦", command=self.send, style="Accent.TButton")
        self.send_btn.pack()
        self.stop_btn = ttk.Button(
            buttons, text="Stop", command=self.stop_generation, style="Soft.TButton",
        )
        tk.Label(
            self.input_frame,
            text="Enter to send  ·  Shift+Enter for a new line  ·  Ctrl+N new chat",
            bg=BG, fg=MUTED, font=(family, 9),
        ).grid(row=1, column=0, sticky="w", padx=2, pady=(6, 0))

        # Setup bar: shown only until the model is actually ready, so the
        # welcome screen never invites typing into a dead end.
        self.setup_bar = tk.Frame(main, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        self.setup_text_var = tk.StringVar(value="Getting ready…")
        tk.Label(
            self.setup_bar, textvariable=self.setup_text_var, bg=CARD, fg=INK,
            font=(family, 10),
        ).pack(side="left", padx=(12, 8), pady=8)
        self.setup_primary_btn = ttk.Button(
            self.setup_bar, text="Download model", command=self._setup_primary, style="Accent.TButton")
        self.setup_primary_btn.pack(side="right", padx=(6, 12), pady=6)
        ttk.Button(
            self.setup_bar, text="Settings", command=self.open_settings, style="Soft.TButton",
        ).pack(side="right", pady=6)

        # Notice bar: friendly errors/receipts with an optional action
        # (Retry, Undo, View log…) instead of raw modal dumps.
        self.notice_bar = tk.Frame(main, bg=ACCENT)
        self.notice_var = tk.StringVar(value="")
        tk.Label(
            self.notice_bar, textvariable=self.notice_var, bg=ACCENT, fg="#ffffff",
            font=(family, 10),
        ).pack(side="left", padx=(12, 8), pady=7)
        self.notice_btn = ttk.Button(self.notice_bar, text="", command=self._notice_button, style="Soft.TButton")
        tk.Button(
            self.notice_bar, text="×", command=self._hide_notice,
            bg=ACCENT, fg="#ffffff", activebackground=ACCENT_HOVER, relief="flat",
            bd=0, cursor="hand2", font=(family, 11, "bold"), padx=8,
        ).pack(side="right")

        statusbar = tk.Frame(main, bg=BG)
        self.status_var = tk.StringVar(value="Starting…")
        tk.Label(
            statusbar, textvariable=self.status_var, bg=BG, fg=MUTED, font=(family, 9)
        ).pack(side="left")
        self.stats_var = tk.StringVar(value="")
        tk.Label(
            statusbar, textvariable=self.stats_var, bg=BG, fg=MUTED, font=(family, 9)
        ).pack(side="right")

        statusbar.pack(side="bottom", fill="x", padx=22, pady=(2, 8))
        self.input_frame.pack(side="bottom", fill="x", padx=22, pady=(6, 4))
        self.setup_bar.pack(side="bottom", fill="x", padx=22, pady=(0, 2), before=self.input_frame)
        self.agent_bar.pack(side="bottom", fill="x", padx=24, pady=(2, 0))
        self.root.bind("<Configure>", self._on_root_resize)
        self._update_examples()
        body.pack(side="top", fill="both", expand=True, padx=22, pady=(0, 2))
        self.input.focus_set()
        self._update_agent_bar()
        self._update_workspace_button()
        self._refresh_session_list()
        self._render_all()
        self._toggle_pet_visibility()
        self._sync_composer()
        self._update_ready_ui()
        self._update_title_label()

    def _build_sidebar(self) -> None:
        family = self.ui_font
        self.sidebar = tk.Frame(self.shell, bg=SIDEBAR_BG, width=284)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=SIDEBAR_BG)
        brand.pack(fill="x", padx=18, pady=(20, 12))
        try:
            mark = self.mark_image.subsample(3, 3)
            self._sidebar_mark = mark
            tk.Label(brand, image=mark, bg=SIDEBAR_BG).pack(side="left")
        except (AttributeError, tk.TclError):
            pass
        tk.Label(
            brand, text="Raonix", bg=SIDEBAR_BG, fg=SIDEBAR_INK,
            font=(family, 16, "bold"),
        ).pack(side="left", padx=(10, 0))
        tk.Label(
            brand, text="✦ private", bg=SIDEBAR_BG, fg=ACCENT,
            font=(family, 9, "bold"),
        ).pack(side="left", padx=(8, 0), pady=(4, 0))

        tk.Button(
            self.sidebar, text="＋  New chat", command=self.new_chat,
            bg=ACCENT, fg="#ffffff", activebackground=ACCENT_HOVER,
            activeforeground="#ffffff", relief="flat", bd=0, cursor="hand2",
            font=(family, 10, "bold"), anchor="center", padx=14, pady=10,
        ).pack(fill="x", padx=14, pady=(0, 12))

        self.session_filter_var = tk.StringVar()
        entry = tk.Entry(
            self.sidebar, textvariable=self.session_filter_var, bg=SIDEBAR_SURFACE,
            fg=SIDEBAR_INK, insertbackground=SIDEBAR_INK, relief="flat", bd=0,
            font=(family, 10),
        )
        entry.pack(fill="x", padx=14, ipady=8)
        self._filter_placeholder = "Search conversations"
        self._filter_entry = entry
        entry.insert(0, self._filter_placeholder)
        entry.configure(fg=SIDEBAR_MUTED)

        def filter_focus_in(_event) -> None:
            if entry.get() == self._filter_placeholder:
                entry.delete(0, "end")
                entry.configure(fg=SIDEBAR_INK)

        def filter_focus_out(_event) -> None:
            if not entry.get().strip():
                entry.delete(0, "end")
                entry.insert(0, self._filter_placeholder)
                entry.configure(fg=SIDEBAR_MUTED)
                self._refresh_session_list()

        entry.bind("<FocusIn>", filter_focus_in)
        entry.bind("<FocusOut>", filter_focus_out)
        self.session_filter_var.trace_add("write", lambda *_: self._refresh_session_list())
        tk.Label(
            self.sidebar, text="Chats", bg=SIDEBAR_BG, fg=SIDEBAR_MUTED,
            font=(family, 9, "bold"), anchor="w",
        ).pack(fill="x", padx=20, pady=(14, 6))

        wrap = tk.Frame(self.sidebar, bg=SIDEBAR_BG)
        wrap.pack(fill="both", expand=True, padx=6)
        self.session_canvas = tk.Canvas(wrap, bg=SIDEBAR_BG, highlightthickness=0, bd=0)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.session_canvas.yview)
        self.session_canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.session_canvas.pack(side="left", fill="both", expand=True)
        self.session_list_frame = tk.Frame(self.session_canvas, bg=SIDEBAR_BG)
        self._session_window = self.session_canvas.create_window(
            (0, 0), window=self.session_list_frame, anchor="nw"
        )
        self.session_list_frame.bind(
            "<Configure>",
            lambda _e: self.session_canvas.configure(scrollregion=self.session_canvas.bbox("all")),
        )
        self.session_canvas.bind(
            "<Configure>",
            lambda e: self.session_canvas.itemconfigure(self._session_window, width=e.width),
        )

        footer = tk.Frame(self.sidebar, bg=SIDEBAR_BG)
        footer.pack(side="bottom", fill="x", padx=12, pady=12)
        self.memory_btn = tk.Button(
            footer, text="Memory · 0", command=self.show_memory,
            bg=SIDEBAR_SURFACE, fg=SIDEBAR_INK, activebackground=ACCENT_SOFT,
            activeforeground=SIDEBAR_INK, relief="flat", bd=0, cursor="hand2",
            font=(family, 9), anchor="w", padx=12, pady=8,
        )
        self.memory_btn.pack(fill="x", pady=2)
        row = tk.Frame(footer, bg=SIDEBAR_BG)
        row.pack(fill="x", pady=2)
        for label, command in (("Settings", self.open_settings), ("Help", self.show_help)):
            tk.Button(
                row, text=label, command=command, bg=SIDEBAR_SURFACE, fg=SIDEBAR_INK,
                activebackground=ACCENT_SOFT, activeforeground=SIDEBAR_INK,
                relief="flat", bd=0, cursor="hand2", font=(family, 9),
                pady=8,
            ).pack(side="left", fill="x", expand=True, padx=(0, 3))
        tk.Label(
            footer, text=f"v{APP_VERSION}  ·  stays on your machine", bg=SIDEBAR_BG,
            fg=SIDEBAR_MUTED, font=(family, 9), anchor="w",
        ).pack(fill="x", pady=(10, 0))

        # Work-mode pet (shown only in Work mode).
        # The pet floats over the main window and wanders around it.
        self.pet_frame = tk.Frame(self.root, bg=BG)
        self.pet_canvas = PetCanvas(
            self.pet_frame, style=self.config.pet_style, size=108, bg=BG,
            on_style_change=self._save_pet_style,
        )
        self.pet_canvas.pack(pady=(6, 0))
        tk.Label(
            self.pet_frame, text="Work pet — click to restyle", bg=BG,
            fg=INK, font=(family, 9), anchor="center",
        ).pack()
        self.pet_frame.place_forget()

    def _refresh_session_list(self) -> None:
        frame = getattr(self, "session_list_frame", None)
        if frame is None:
            return
        for child in frame.winfo_children():
            child.destroy()
        query = self.session_filter_var.get().strip().lower() if hasattr(self, "session_filter_var") else ""
        if query == getattr(self, "_filter_placeholder", "").lower():
            query = ""
        sessions = [s for s in self.sessions.list() if not s.is_empty]
        if query:
            sessions = [s for s in sessions if self.sessions.matches(s, query)]
        if not sessions:
            text = (f"No matches for “{query}”" if query
                    else "No conversations yet — start your first chat below.")
            tk.Label(
                frame, text=text, bg=SIDEBAR_BG, fg=SIDEBAR_MUTED,
                wraplength=240, font=(self.ui_font, 10), anchor="w",
            ).pack(fill="x", padx=14, pady=10)
            return
        if query:
            for session in sessions:
                self._session_row(session, snippet=self.sessions.search_snippet(session, query))
            return
        # Date groups (Today / Yesterday / Earlier), ChatGPT-style.
        groups: list[tuple[str, list]] = []
        for session in sessions:
            label = self._date_group(session.updated)
            if groups and groups[-1][0] == label:
                groups[-1][1].append(session)
            else:
                groups.append((label, [session]))
        for label, group in groups:
            tk.Label(
                frame, text=label, bg=SIDEBAR_BG, fg=SIDEBAR_MUTED,
                font=(self.ui_font, 9, "bold"), anchor="w",
            ).pack(fill="x", padx=16, pady=(10, 3))
            for session in group:
                self._session_row(session)

    @staticmethod
    def _date_group(stamp: str) -> str:
        try:
            parsed = time.strptime(stamp, "%Y-%m-%dT%H:%M:%S")
        except (TypeError, ValueError):
            return "Earlier"
        today = time.localtime()
        day = 86400
        diff = int(time.mktime(today) - time.mktime(parsed)) // day
        if diff <= 0 and (parsed.tm_year, parsed.tm_yday) == (today.tm_year, today.tm_yday):
            return "Today"
        if diff == 1:
            return "Yesterday"
        if diff < 7 and parsed.tm_year == today.tm_year:
            return "Previous 7 days"
        return "Earlier"

    def _session_row(self, session, snippet: str = "") -> None:
        family = self.ui_font
        active = session.id == getattr(self.session, "id", "")
        bg = ACCENT if active else SIDEBAR_BG
        hover = ACCENT_HOVER if active else SIDEBAR_SURFACE
        row = tk.Frame(self.session_list_frame, bg=bg, cursor="hand2")
        row.pack(fill="x", pady=1, padx=2)
        # Visible ⋯ menu (right-click still works for those who know it).
        kebab = tk.Button(
            row, text="⋯", bg=bg, fg="#ffffff" if active else SIDEBAR_MUTED,
            activebackground=hover, activeforeground="#ffffff",
            relief="flat", bd=0, cursor="hand2", font=(family, 11, "bold"),
            padx=6, pady=0,
            command=lambda b=None, s=session: None,
        )
        kebab.pack(side="right", padx=(0, 4), pady=(4, 0))
        kebab.configure(command=lambda w=kebab, s=session: self._session_menu_at(w, s))
        title = tk.Label(
            row, text=session.title or "New chat", bg=bg,
            fg="#ffffff" if active else SIDEBAR_INK, anchor="w", justify="left",
            wraplength=178, font=(family, 10, "bold" if active else "normal"),
        )
        title.pack(fill="x", padx=9, pady=(5, 0))
        meta_text = snippet or f"{MODE_LABELS.get(session.mode, 'Chat')} · {self._friendly_time(session.updated)}"
        meta = tk.Label(
            row, text=meta_text,
            bg=bg, fg="#ecfeff" if active else SIDEBAR_MUTED, anchor="w",
            wraplength=190, font=(family, 9),
        )
        meta.pack(fill="x", padx=9, pady=(0, 5))
        for widget in (row, title, meta):
            widget.bind("<Button-1>", lambda _e, sid=session.id: self._select_session(sid))
            widget.bind("<Button-3>", lambda e, s=session: self._session_menu(e, s))
            widget.bind("<Enter>", lambda _e, r=row, c=hover: r.configure(bg=c))
            widget.bind("<Leave>", lambda _e, r=row, c=bg: r.configure(bg=c))

    @staticmethod
    def _friendly_time(stamp: str) -> str:
        try:
            parsed = time.strptime(stamp, "%Y-%m-%dT%H:%M:%S")
        except (TypeError, ValueError):
            return ""
        now = time.localtime()
        if (parsed.tm_year, parsed.tm_yday) == (now.tm_year, now.tm_yday):
            return time.strftime("%H:%M", parsed)
        if parsed.tm_year == now.tm_year:
            return time.strftime("%b %d", parsed)
        return time.strftime("%Y-%m-%d", parsed)

    def _session_menu_at(self, widget, session) -> None:
        if self.generating:
            self._show_notice("Wait for the current reply, or press Stop, before switching chats.")
            return
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Rename", command=lambda: self._rename_session(session.id))
        menu.add_command(label="Delete", command=lambda: self._delete_session(session.id))
        try:
            x = widget.winfo_rootx()
            y = widget.winfo_rooty() + widget.winfo_height()
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _select_session(self, session_id: str) -> None:
        if self.generating:
            self._show_notice("Wait for the current reply, or press Stop, before switching chats.")
            return
        if getattr(self.session, "id", "") == session_id:
            return
        self._save_session()
        session = self.sessions.load(session_id)
        if session is None:
            self._refresh_session_list()
            return
        self.session = session
        self.config.mode = session.mode
        self.config.last_session_id = session.id
        save_config(self.config)
        self.history = session.messages
        self.histories[session.mode] = self.history
        self._apply_sampling()
        self._session_new_memories = []
        self._stream = self._blank_stream()
        self._update_mode_buttons()
        self.mode_hint_var.set(MODE_TAGLINES.get(session.mode, ""))
        self._build_examples()
        self._refresh_session_list()
        self._update_examples()
        self._update_agent_bar()
        self._render_all()
        self.stats_var.set("")
        self.status_var.set(session.title or "Conversation loaded.")
        self.input.focus_set()

    def _session_menu(self, event, session) -> None:
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Rename", command=lambda: self._rename_session(session.id))
        menu.add_command(label="Delete", command=lambda: self._delete_session(session.id))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _rename_session(self, session_id: str) -> None:
        from tkinter import simpledialog
        session = self.sessions.load(session_id)
        if session is None:
            return
        title = simpledialog.askstring(
            "Rename conversation", "New title:", initialvalue=session.title, parent=self.root
        )
        if not title:
            return
        session.title = title.strip()[:80] or session.title
        session.title_generated = True
        self.sessions.save(session)
        if getattr(self.session, "id", "") == session_id:
            self.session.title = session.title
        self._refresh_session_list()

    def _delete_session(self, session_id: str) -> None:
        session = self.sessions.load(session_id)
        if session is None:
            return
        if not messagebox.askyesno(
            "Delete conversation",
            f"Delete “{session.title}”? This cannot be undone.",
            parent=self.root,
        ):
            return
        self.sessions.delete(session_id)
        if getattr(self.session, "id", "") == session_id:
            remaining = self.sessions.list()
            if remaining:
                self.session = remaining[0]
                self.history = self.session.messages
                self.config.mode = self.session.mode
                self.config.last_session_id = self.session.id
                save_config(self.config)
                self._apply_sampling()
                self._update_mode_buttons()
                self._build_examples()
                self._render_all()
            else:
                self.new_chat()
        self._refresh_session_list()
        self._update_examples()

    def _save_session(self) -> None:
        session = getattr(self, "session", None)
        if session is None:
            return
        session.messages = self.history
        session.mode = self.config.mode
        if not session.is_empty:
            if not self.sessions.save(session):
                SAVE_ERROR["message"] = "Raonix couldn't save this conversation."
        self.config.last_session_id = session.id
        save_config(self.config)
        self._update_title_label()

    def _on_toggle_agent(self) -> None:
        want = bool(self.agent_var.get())
        if want:
            workspace = self._workspace_path()
            allowed = messagebox.askyesno(
                "Let Raonix use tools?",
                "In Work mode, Raonix can read and change files and run "
                "commands inside one workspace folder:\n\n"
                f"{workspace}\n\n"
                "Raonix will ask for your OK before every file change, "
                "deletion, or command — nothing runs without your tap. "
                "You can stop it any time with the Stop button.\n\n"
                "Turn Agent mode on?",
                parent=self.root,
            )
            if not allowed:
                self.agent_var.set(False)
                want = False
        self.config.work_agent = want
        save_config(self.config)
        self._update_agent_bar()
        self.status_var.set(
            "Agent on — Raonix will ask before every change." if self.config.work_agent
            else "Agent off — Work replies in chat only."
        )

    def _update_agent_bar(self) -> None:
        bar = getattr(self, "agent_bar", None)
        if bar is None:
            return
        if self.config.mode == MODE_WORK:
            if not bar.winfo_ismapped():
                self._update_examples()
                bar.pack(side="bottom", fill="x", padx=24, pady=(2, 0), before=self.input_frame)
        else:
            bar.pack_forget()

    def _update_workspace_button(self) -> None:
        button = getattr(self, "workspace_btn", None)
        if button is None:
            return
        workspace = Path(self.config.workspace_dir or DEFAULT_WORKSPACE)
        label = workspace.name or str(workspace)
        button.configure(text=f"Workspace: {label}  ·  change")

    def choose_workspace(self) -> None:
        initial = self.config.workspace_dir or str(DEFAULT_WORKSPACE)
        path = filedialog.askdirectory(
            title="Choose a workspace folder for Agent mode", initialdir=initial,
            parent=self.root,
        )
        if not path:
            return
        self.config.workspace_dir = path
        save_config(self.config)
        self._update_workspace_button()
        self.status_var.set(f"Workspace set to {path}")


    # ------------------------------------------------- notices / ready UI ----
    def _show_notice(self, text: str, action_label: str = "", action=None) -> None:
        bar = getattr(self, "notice_bar", None)
        if bar is None:
            self.status_var.set(text)
            return
        self.notice_var.set(text)
        self._notice_action = action
        btn = getattr(self, "notice_btn", None)
        if btn is not None:
            if action_label:
                btn.configure(text=action_label)
                btn.pack(side="right", padx=(0, 4), pady=4, before=bar.winfo_children()[-1])
            else:
                btn.pack_forget()
        if not bar.winfo_ismapped():
            bar.pack(side="bottom", fill="x", padx=22, pady=(0, 4), before=self.input_frame)
        self.status_var.set(text)

    def _hide_notice(self) -> None:
        self._notice_action = None
        bar = getattr(self, "notice_bar", None)
        if bar is not None:
            bar.pack_forget()

    def _notice_button(self) -> None:
        action, self._notice_action = self._notice_action, None
        self._hide_notice()
        if callable(action):
            action()

    def _show_error(self, raw: str, retry=None) -> None:
        """Friendly error via the notice bar; raw detail goes to the log."""
        title, friendly = friendly_error(raw)
        self._append_log(f"Error: {raw}")
        self._append_log(friendly)
        if retry is not None:
            self._show_notice(f"{title}. {friendly}", "Try again", retry)
        else:
            self._show_notice(f"{title}. {friendly}", "Details", self.show_log)

    def _sync_composer(self) -> None:
        send_btn = getattr(self, "send_btn", None)
        stop_btn = getattr(self, "stop_btn", None)
        if send_btn is None:
            return
        if self.generating:
            send_btn.pack_forget()
            if stop_btn is not None:
                stop_btn.pack()
        else:
            if stop_btn is not None:
                stop_btn.pack_forget()
            send_btn.pack()
            send_btn.configure(state="normal" if self.server_ready else "disabled")

    def _setup_primary(self) -> None:
        if resolve_model(self.config.model_path) is None:
            self.download_model()
        elif resolve_server(self.config.server_bin) is None:
            self.open_settings()
        else:
            self.start_server(user_initiated=True)

    def _update_ready_ui(self) -> None:
        bar = getattr(self, "setup_bar", None)
        if bar is None:
            return
        ready = bool(getattr(self, "server_ready", False))
        if ready:
            bar.pack_forget()
            self._sync_composer()
            return
        model = resolve_model(self.config.model_path)
        server = resolve_server(self.config.server_bin)
        if getattr(self, "_downloading", False):
            self.setup_text_var.set("Downloading your model…")
            self.setup_primary_btn.configure(text="View download", state="normal")
        elif model is None:
            self.setup_text_var.set(
                "One-time setup: download the model (about 16 GB) to start chatting. It stays on this computer.")
            self.setup_primary_btn.configure(text="Download model", state="normal")
        elif server is None:
            self.setup_text_var.set(
                "The model is here, but the program that runs it isn't. "
                "Open Settings → Model & server → Build… to install it.")
            self.setup_primary_btn.configure(text="Open Settings", state="normal")
        elif getattr(self, "_server_busy", False):
            self.setup_text_var.set("Starting your model… this can take a minute the first time.")
            self.setup_primary_btn.configure(text="Starting…", state="disabled")
        else:
            self.setup_text_var.set("Your model is ready to start. Starting it here is one click — no settings needed.")
            self.setup_primary_btn.configure(text="Start model", state="normal")
        bar.pack(side="bottom", fill="x", padx=22, pady=(0, 2), before=self.input_frame)
        self._sync_composer()

    # -------------------------------------------------- first-run tour ----
    def _maybe_show_onboarding(self) -> None:
        if self._shutdown or not self.first_run:
            return
        if getattr(self, "onboarding_win", None) is not None:
            return
        self.onboarding_win = OnboardingWindow(self)

    def _finish_onboarding(self) -> None:
        if not getattr(self, "first_run", False):
            return
        self.first_run = False
        self.config.onboarding_done = True
        save_config(self.config)

    def show_guided_tour(self) -> None:
        win = getattr(self, "onboarding_win", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.lift()
                    return
            except tk.TclError:
                pass
        self.onboarding_win = OnboardingWindow(self)

    def _toggle_sidebar(self) -> None:
        sidebar = getattr(self, "sidebar", None)
        if sidebar is None:
            return
        if self._sidebar_collapsed:
            sidebar.pack(side="left", fill="y", before=self.main)
            self._sidebar_collapsed = False
        else:
            sidebar.pack_forget()
            self._sidebar_collapsed = True
        self._on_root_resize()

    def _on_root_resize(self, _event=None) -> None:
        # Hide the mode hint (and then the thinking checkbox) when the
        # window gets narrow instead of clipping controls at the edge.
        label = getattr(self, "mode_hint_label", None)
        if label is None or not hasattr(self, "root"):
            return
        try:
            width = self.root.winfo_width()
        except tk.TclError:
            return
        narrow = width < 1020
        if narrow == self._hint_visible:
            self._hint_visible = not narrow
            if narrow:
                label.pack_forget()
            else:
                label.pack(side="right")
        check = getattr(self, "show_reasoning_check", None)
        if check is not None:
            very_narrow = width < 1020
            if very_narrow and check.winfo_ismapped():
                check.pack_forget()
                self._reasoning_hidden = True
            elif not very_narrow and getattr(self, "_reasoning_hidden", False):
                if self._hint_visible:
                    check.pack(side="left", padx=(16, 0), before=self.mode_hint_label)
                else:
                    check.pack(side="left", padx=(16, 0))
                self._reasoning_hidden = False

    def _update_title_label(self) -> None:
        title_var = getattr(self, "title_var", None)
        if title_var is not None:
            title_var.set(self.session.title or "New chat")
        # Also mirror into the (now hidden) model label var for compat.
        mv = getattr(self, "model_var", None)
        if mv is not None:
            mv.set(self.session.title or "New chat")

    # Edit-menu actions routed to the composer editor.
    def _focused_editor(self):
        editor = getattr(self, "input_editor", None)
        if editor is None:
            return None
        try:
            if self.root.focus_get() == self.input:
                return editor
        except tk.TclError:
            pass
        return editor

    def _edit_undo(self):
        self._focused_editor().undo()

    def _edit_redo(self):
        self._focused_editor().redo()

    def _edit_cut(self):
        self._focused_editor().cut()

    def _edit_copy(self):
        self._focused_editor().copy()

    def _edit_paste(self):
        self._focused_editor().paste()

    def _edit_select_all(self):
        self._focused_editor().select_all()

    # Agent approvals: the worker thread blocks here; the UI dialog decides.
    def _request_agent_approval(self, call) -> bool:
        approval_id = f"{call.name}-{time.monotonic_ns()}"
        event = threading.Event()
        self._approvals[approval_id] = event
        self.q.put(("agent_approval", approval_id, call.name, call.args))
        # Wait in slices so closing the app can't hang the worker forever.
        waited = 0.0
        while waited < 600 and not self._shutdown:
            if event.wait(0.2):
                break
            waited += 0.2
        self._approvals.pop(approval_id, None)
        return bool(self._approval_results.pop(approval_id, False))

    def _handle_agent_approval(self, approval_id: str, name: str, args: dict) -> None:
        workspace = self._workspace_path()
        summary = summarize_call(type("C", (), {"name": name, "args": args})())
        verbs = {
            "write_file": "Write a file", "append_file": "Add to a file",
            "make_dir": "Create a folder", "delete_path": "DELETE",
            "move_path": "Move/rename", "run_command": "Run a command",
        }
        verb = verbs.get(name, name)
        lines = [f"{verb} in your workspace?", "", summary, "", f"Workspace: {workspace}"]
        if name == "delete_path":
            lines.append("")
            lines.append("This permanently removes the path above. This cannot be undone.")
        if name == "write_file":
            content = str((args or {}).get("content", ""))
            preview = "\n".join(content.splitlines()[:12])
            lines += ["", "File content starts:", preview[:1200]]
        if name == "run_command":
            lines.append("")
            lines.append("Commands run on this computer. Only allow ones you expect.")
        allowed = messagebox.askyesno(
            f"Raonix Agent — {verb}?", "\n".join(lines), parent=self.root,
        )
        self._approval_results[approval_id] = bool(allowed)
        event = self._approvals.get(approval_id)
        if event is not None:
            event.set()
        self.status_var.set("Agent action allowed." if allowed else "Agent action declined.")

    def _load_icons(self) -> None:
        self.mark_image = None
        self.window_icon = None
        try:
            icon = ASSETS_DIR / "icon.png"
            if icon.is_file():
                self.window_icon = tk.PhotoImage(file=str(icon))
                self.root.iconphoto(True, self.window_icon)
            mark = ASSETS_DIR / "mark.png"
            if mark.is_file():
                self.mark_image = tk.PhotoImage(file=str(mark))
        except tk.TclError:
            pass

    def _build_examples(self) -> None:
        if not hasattr(self, "examples_bar"):
            return
        for child in self.examples_bar.winfo_children():
            child.destroy()
        tk.Label(
            self.examples_bar, text="Suggestions", bg=BG, fg=MUTED,
            font=(self.ui_font, 9, "bold"),
        ).pack(side="left", padx=(2, 8))
        for example_label, example_prompt in EXAMPLES.get(self.config.mode, EXAMPLES[MODE_CHAT]):
            self._chip(example_label, example_prompt)

    def _chip(self, text: str, prompt: str) -> None:
        button = tk.Button(
            self.examples_bar, text=text, command=lambda: self._use_example(prompt),
            bg=CARD, fg=INK, activebackground=ACCENT_SOFT,
            activeforeground=INK, relief="flat", bd=0, padx=14, pady=7,
            cursor="hand2", font=(self.ui_font, 10),
            highlightbackground=BORDER, highlightthickness=1,
        )
        button.pack(side="left", padx=(0, 8))
        button.bind(
            "<Enter>",
            lambda _e, b=button: b.configure(bg=ACCENT_SOFT, highlightbackground=ACCENT),
        )
        button.bind(
            "<Leave>",
            lambda _e, b=button: b.configure(bg=CARD, highlightbackground=BORDER),
        )

    def _use_example(self, prompt: str) -> None:
        self.input_editor.set_text(prompt)
        self.input.focus_set()

    def _update_examples(self) -> None:
        bar = getattr(self, "examples_bar", None)
        input_frame = getattr(self, "input_frame", None)
        if bar is None or input_frame is None:
            return
        if self.history or self.generating:
            bar.pack_forget()
            return
        anchor = None
        if self.config.mode == MODE_WORK:
            agent_bar = getattr(self, "agent_bar", None)
            if agent_bar is not None and agent_bar.winfo_ismapped():
                anchor = agent_bar
        anchor = anchor or input_frame
        bar.pack(side="bottom", fill="x", padx=22, pady=(6, 0), before=anchor)

    def _workspace_path(self) -> Path:
        raw = self.config.workspace_dir or str(DEFAULT_WORKSPACE)
        path = Path(raw).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            path = DEFAULT_WORKSPACE
            path.mkdir(parents=True, exist_ok=True)
        return path

    def _update_mode_buttons(self) -> None:
        if not hasattr(self, "mode_buttons"):
            return
        for key, button in self.mode_buttons.items():
            active = key == self.config.mode
            button.configure(
                bg=ACCENT if active else SURFACE,
                fg="#ffffff" if active else INK,
                activebackground=ACCENT_HOVER if active else BORDER,
                activeforeground="#ffffff" if active else INK,
                state="disabled" if self.generating else "normal",
            )

    def set_mode(self, mode: str) -> None:
        if mode not in MODE_LABELS or mode == self.config.mode:
            return
        if self.generating:
            self._show_notice("Stop the current reply before switching modes.")
            return
        old_mode = self.config.mode
        start_new = False
        if self.history:
            choice = messagebox.askyesnocancel(
                f"Switch to {MODE_LABELS[mode]}?",
                f"This conversation already has messages.\n\n"
                f"Yes — continue this conversation in {MODE_LABELS[mode]} mode.\n"
                f"No — start a new {MODE_LABELS[mode]} chat and keep this one as-is.\n"
                f"Cancel — stay in {MODE_LABELS[self.config.mode]} mode.",
                parent=self.root,
            )
            if choice is None:
                return
            start_new = choice is False
        if start_new:
            self._save_session()
            self.config.mode = mode
            self.session = self.sessions.create(mode)
            self.config.last_session_id = self.session.id
            save_config(self.config)
            self.history = self.session.messages
            self.histories = {mode: self.history}
        else:
            self.config.mode = mode
            self.session.mode = mode
            self.history = self.session.messages
            self.histories[mode] = self.history
        # Keep the per-mode Max-answer-tokens default only if untouched.
        try:
            ctx_now = int(self.config.ctx_size)
        except (TypeError, ValueError):
            ctx_now = 64000
        old_default = ctx_now if old_mode == MODE_WORK else 4000
        if int(self.config.max_tokens or 0) == old_default:
            self.config.max_tokens = ctx_now if mode == MODE_WORK else 4000
        self._save_session()
        self._update_title_label()
        self._apply_sampling()
        self._read_gen_settings()
        self._update_mode_buttons()
        self.mode_hint_var.set(MODE_TAGLINES.get(mode, ""))
        self._build_examples()
        self._update_agent_bar()
        self._render_all()
        self._update_examples()
        self._refresh_session_list()
        self.stats_var.set("")
        self.status_var.set(f"{MODE_LABELS[mode]} mode. {MODE_TAGLINES[mode]}")
        self.input.focus_set()
        self._toggle_pet_visibility()

    def _toggle_pet_visibility(self) -> None:
        if not hasattr(self, "pet_frame"):
            return
        if self.config.mode == MODE_WORK and bool(getattr(self.config, "pet_enabled", False)):
            if not self.pet_frame.winfo_manager():
                self._show_pet()
        else:
            self._hide_pet()

    def _hide_pet(self) -> None:
        frame = getattr(self, "pet_frame", None)
        if frame is not None:
            frame.place_forget()
        job = getattr(self, "_roam_job", None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
            self._roam_job = None

    def _show_pet(self) -> None:
        frame = self.pet_frame
        try:
            w = self.root.winfo_width()
            h = self.root.winfo_height()
        except tk.TclError:
            return
        if w <= 0 or h <= 0:
            # The window is not mapped yet; retry shortly.
            self.root.after(300, self._show_pet)
            return
        tw = frame.winfo_width() or 120
        th = frame.winfo_height() or 60
        x = 4
        y = max(4, min(h - th - 4, max(4, (h - th) // 2)))
        frame.place(x=x, y=y)
        if getattr(self, "_roam_job", None) is None:
            self._roam_job = self.root.after(700, self._roam_pet_tick)

    def _roam_pet_tick(self) -> None:
        """Move the pet toward a random spot in the window; it hops sometimes."""
        frame = getattr(self, "pet_frame", None)
        if frame is None or not frame.winfo_exists():
            self._roam_job = None
            return
        try:
            w = self.root.winfo_width()
            h = self.root.winfo_height()
        except tk.TclError:
            return
        if w <= 0 or h <= 0:
            self._roam_job = self.root.after(300, self._roam_pet_tick)
            return
        info = frame.place_info()
        if not info:
            self._roam_job = None
            return
        x = int(info.get("x", 0) or 0)
        y = int(info.get("y", 0) or 0)
        tw = frame.winfo_width() or 120
        th = frame.winfo_height() or 60
        max_x = max(0, w - tw - 4)
        max_y = max(0, h - th - 4)
        tx = random.uniform(4, max(5, max_x + 4))
        ty = random.uniform(4, max(5, max_y + 4))
        step = random.uniform(6, 16)
        dx = max(-step, min(step, tx - x))
        if random.random() < 0.2:
            dy = random.uniform(-8, 8)  # hop
        else:
            dy = max(-step, min(step, ty - y))
        frame.place(x=x + dx, y=y + dy)
        delay = random.uniform(350, 900)
        self._roam_job = self.root.after(delay, self._roam_pet_tick)

    def _save_pet_style(self) -> None:
        if hasattr(self, "pet_canvas"):
            self.config.pet_style = self.pet_canvas.style_key
            save_config(self.config)

    def _set_pet_generating(self, value: bool) -> None:
        if not hasattr(self, "pet_canvas"):
            return
        self.pet_canvas.set_generating(value)

    def _set_mode_buttons_enabled(self, enabled: bool) -> None:
        if not hasattr(self, "mode_buttons"):
            return
        for button in self.mode_buttons.values():
            button.configure(state="normal" if enabled else "disabled")

    def _selection_logical(self) -> str:
        """Return the selected chat text in logical order.

        The chat widget stores shaped, bidi-reordered text, so a raw selection
        would save reversed Persian into memory. Match the selection against
        the logical history and translate it back with the bidi maps.
        """
        try:
            selected = self.chat.get("sel.first", "sel.last")
        except tk.TclError:
            return ""
        if not selected.strip():
            return ""
        candidates = [selected]
        stripped = selected.strip("\n")
        if stripped != selected:
            candidates.append(stripped)
        for message in reversed(self.history):
            for key in ("content", "reasoning"):
                logical = message.get(key) or ""
                if not logical:
                    continue
                visual, _, v2l = to_visual(logical)
                for needle in candidates:
                    pos = visual.find(needle)
                    if pos == -1:
                        continue
                    indices = sorted({
                        v2l[i]
                        for i in range(pos, min(pos + len(needle), len(v2l)))
                    })
                    if indices:
                        return "".join(logical[i] for i in indices)
        # Selections that span several messages (for example Select all) cannot
        # be matched to a single message. Rebuild them from the logical history.
        contained: list[str] = []
        for message in self.history:
            logical = message.get("content") or ""
            if not logical.strip():
                continue
            visual = to_visual(logical)[0]
            if visual and visual in selected:
                contained.append(logical)
        if len(contained) > 1:
            return "\n\n".join(contained)
        try:
            full_visual = self.chat.get("1.0", "end-1c")
        except tk.TclError:
            full_visual = ""
        if full_visual and selected.strip() == full_visual.strip():
            parts = [
                message.get("content", "")
                for message in self.history
                if message.get("content", "").strip()
            ]
            if parts:
                return "\n\n".join(parts)
        return stripped

    def _remember_selection(self) -> None:
        text = self._selection_logical()
        if not text:
            self.status_var.set("Select some text first, then right-click it.")
            return
        if self.memory.add(text, source="selection", mode=self.config.mode):
            self._update_memory_button()
            self.status_var.set("Saved to shared memory.")
        else:
            self.status_var.set("That is already in memory.")

    def _copy_chat_selection(self, _event=None):
        text = self._selection_logical()
        if not text:
            return "break"
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_var.set("Copied.")
        return "break"

    def _index_in(self, index: str, start: str, end: str) -> bool:
        try:
            return self.chat.compare(index, ">=", start) and self.chat.compare(index, "<", end)
        except tk.TclError:
            return False

    def _on_chat_motion(self, event) -> None:
        try:
            index = self.chat.index(f"@{event.x},{event.y}")
        except tk.TclError:
            return
        interactive = (
            any(self._index_in(index, s, e) for s, e, _ in self.md.links)
            or any(self._index_in(index, s, e) for s, e, _ in self.md.code_copies)
            or any(self._index_in(index, s, e) for s, e, _, _ in self._msg_actions)
        )
        self.chat.configure(cursor="hand2" if interactive else "")
        return None

    def _on_chat_click(self, event):
        """Open links, copy code, and run per-message Copy/Retry actions."""
        try:
            index = self.chat.index(f"@{event.x},{event.y}")
        except tk.TclError:
            return None
        for start, end, kind, msg_index in self._msg_actions:
            if self._index_in(index, start, end):
                if kind == "copy":
                    self._copy_message(msg_index)
                elif kind == "retry":
                    self._retry_from(msg_index)
                return "break"
        for start, end, code in self.md.code_copies:
            if self._index_in(index, start, end):
                self.root.clipboard_clear()
                self.root.clipboard_append(code)
                self.status_var.set("Code copied.")
                return "break"
        for start, end, url in self.md.links:
            if self._index_in(index, start, end):
                parsed = urlparse(url)
                if parsed.scheme in ("http", "https"):
                    webbrowser.open(url)
                    self.status_var.set("Opening link in your browser…")
                else:
                    self._show_notice(f"That link ({url}) can't be opened by Raonix.")
                return "break"
        return None

    def _copy_message(self, msg_index: int) -> None:
        if not (0 <= msg_index < len(self.history)):
            return
        text = self.history[msg_index].get("content", "")
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.status_var.set("Copied.")

    def _retry_from(self, msg_index: int) -> None:
        """Regenerate: drop everything from the prompt before this reply, resend it."""
        if self.generating or not (0 <= msg_index < len(self.history)):
            return
        user_idx = msg_index - 1
        while user_idx >= 0 and self.history[user_idx].get("role") != "user":
            user_idx -= 1
        if user_idx < 0:
            return
        prompt = self.history[user_idx].get("content", "")
        del self.history[user_idx:]
        self._tool_log = []
        self._render_all()
        self._save_session()
        self.input_editor.set_text(prompt)
        self.send()

    def _show_chat_menu(self, event) -> None:
        try:
            self.chat_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.chat_menu.grab_release()

    # ---------------------------------------------------------- rendering ---

    @staticmethod
    def _blank_stream() -> dict:
        return {"reasoning": "", "content": "", "reasoning_header": False, "content_started": False}

    def _append_tool_line(self, text: str, tag: str) -> None:
        if self.generating:
            self._tool_log.append((text, tag))
        self.chat.configure(state="normal")
        self.chat.insert("end", "\n" + text + "\n", tag)
        self.chat.configure(state="disabled")
        self.chat.see("end")
        if self.generating:
            # Keep agent tool logs above the final streamed answer.
            self._stream_block_start = self.chat.index("end-1c")

    def _apply_session_title(self, session_id: str, raw: str) -> None:
        title = clean_title(raw)
        if not title:
            return
        session = self.sessions.load(session_id)
        if session is None or session.title_generated:
            return  # never clobber a name the user chose themselves
        session.title = title
        session.title_generated = True
        self.sessions.save(session)
        if getattr(self.session, "id", "") == session_id:
            self.session.title = title
            self.session.title_generated = True
            self._update_title_label()
        self._refresh_session_list()

    def _append(self, text: str, tag: str | None = None, rtl: bool | None = None) -> None:
        if not text:
            return
        if rtl is None:
            rtl = is_rtl(text)
        text = to_visual(text)[0]
        at_bottom = self.chat.yview()[1] >= 0.995
        self.chat.configure(state="normal")
        start = self.chat.index("end-1c")
        if tag:
            self.chat.insert("end", text, tag)
        else:
            self.chat.insert("end", text)
        if rtl:
            self.chat.tag_add("rtl", start, "end-1c")
        self.chat.configure(state="disabled")
        if at_bottom:
            self.chat.see("end")

    def _append_action(self, label: str, kind: str, msg_index: int) -> None:
        self.chat.configure(state="normal")
        start = self.chat.index("end-1c")
        self.chat.insert("end", label, "msg_action")
        end = self.chat.index("end-1c")
        self.chat.configure(state="disabled")
        self._msg_actions.append((start, end, kind, msg_index))

    def _name_line(self, name: str, message: dict, rtl: bool) -> None:
        self._append(name + "  ", "user_name" if name == "You" else "assistant_name", rtl=rtl)
        ts = message.get("ts", "")
        self._append((f"{ts}\n" if ts else "\n"), "msg_time", rtl=False)

    def _render_all(self) -> None:
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self._msg_actions.clear()
        self.md.reset_interactive()
        if not self.history:
            self._show_welcome()
            return
        for idx, message in enumerate(self.history):
            if message["role"] == "user":
                rtl = is_rtl(message["content"])
                self._name_line("You", message, rtl)
                self._append(message["content"] + "\n", "user")
            else:
                content = message.get("content", "")
                rtl = is_rtl(content) or is_rtl(message.get("reasoning", ""))
                self._name_line("Raonix", message, rtl)
                for tool_text, tool_tag in message.get("tools", []):
                    self._append(tool_text + "\n", tool_tag, rtl=False)
                if self.config.show_reasoning and message.get("reasoning"):
                    self._append("Thinking\n", "reasoning_label", rtl=rtl)
                    self._append(message["reasoning"] + "\n", "reasoning")
                self.chat.configure(state="normal")
                self.md.render(wrap_bare_code(content), base_tag="assistant")
                self.chat.configure(state="disabled")
                if message.get("meta"):
                    self._append(message["meta"] + "\n", "meta", rtl=rtl)
                if content.strip():
                    self._append_action("Copy", "copy", idx)
                    self._append("   ", "assistant", rtl=False)
                    self._append_action("Retry", "retry", idx)
                    self._append("\n", "assistant", rtl=False)
        self.chat.see("end")

    def _show_welcome(self) -> None:
        mode = self.config.mode
        hero = "What can I help with?" if mode == MODE_CHAT else "What should we build?"
        self._append(f"{hero}\n", "welcome_hero")
        self._append(
            f"{MODE_LABELS[mode]} mode — {MODE_TAGLINES.get(mode, '')}\n",
            "welcome",
        )
        self._append(
            "✦ Private local AI · powered by Raon-1 mini on this computer\n",
            "welcome_magic",
        )
        if not getattr(self, "server_ready", False):
            self._append("\nAlmost ready\n", "welcome_sub")
            self._append(
                "Finish the one-time setup in the bar below the message box. "
                "Large downloads show progress and can resume if interrupted.\n",
                "welcome",
            )
        else:
            self._append(
                "\nPick a suggestion below or type in the box — Enter sends, Shift+Enter adds a line.\n",
                "welcome",
            )
        self._append("\nGood to know\n", "welcome_sub")
        self._append("• Memory is shared across Chat and Work; Raonix asks before saving personal details.\n", "welcome")
        self._append("• Dial reasoning from None (fast) to Max (deepest thinking).\n", "welcome")
        self._append("• Chats stay on this machine as plain files on your account.\n", "welcome")
        self.chat.see("1.0")

    def _begin_assistant(self) -> None:
        self._stream = self._blank_stream()
        self._stream_dirty = False
        self._append("\n", "assistant")
        self._stream_name_start = self.chat.index("end-1c")
        self._append("Raonix\n", "assistant_name")
        self._stream_block_start = self.chat.index("end-1c")

    def _redraw_stream(self) -> None:
        start = getattr(self, "_stream_block_start", None)
        if start is None:
            return
        reasoning = self._stream.get("reasoning", "")
        content = self._stream.get("content", "")
        self.chat.configure(state="normal")
        self.chat.delete(start, "end-1c")
        if self.config.show_reasoning and reasoning:
            self._insert_stream("Thinking\n", "reasoning_label")
            self._insert_stream(reasoning + "\n", "reasoning")
        if content:
            if self.config.show_reasoning and reasoning:
                self.chat.insert("end", "\n", "assistant")
            self._insert_stream(content + "\n", "assistant")
        rtl = is_rtl(reasoning) or is_rtl(content)
        name_start = getattr(self, "_stream_name_start", None)
        if name_start:
            line = name_start.split(".")[0]
            if rtl:
                self.chat.tag_add("rtl", name_start, f"{line}.end")
            else:
                self.chat.tag_remove("rtl", name_start, f"{line}.end")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def _insert_stream(self, text: str, tag: str) -> None:
        start = self.chat.index("end-1c")
        self.chat.insert("end", to_visual(text)[0], tag)
        if is_rtl(text):
            self.chat.tag_add("rtl", start, "end-1c")

    def _on_toggle_reasoning(self) -> None:
        self.config.show_reasoning = bool(self.show_reasoning_var.get())
        save_config(self.config)
        if not self.generating:
            self._render_all()

    # ---------------------------------------------------------- settings ----

    def _read_gen_settings(self) -> None:
        label = self.effort_var.get()
        effort = REASONING_LABEL_TO_KEY.get(label, label)
        if effort in REASONING_LEVELS:
            self.config.reasoning_effort = effort
        self._apply_sampling()
        try:
            ctx = int(self.config.ctx_size)
        except (TypeError, ValueError):
            ctx = 64000
        # Respect the user's Advanced setting; only clamp it into range.
        # (Mode defaults are applied at switch time in set_mode, and only
        # when the user hasn't customised the value.)
        try:
            wanted = int(self.config.max_tokens)
        except (TypeError, ValueError):
            wanted = 4000 if self.config.mode == MODE_CHAT else ctx
        self.config.max_tokens = max(128, min(wanted, ctx))

    def _apply_sampling(self) -> None:
        self.config.temperature = 1.0
        self.config.top_p = 0.95
        self.config.top_k = 20
        self.config.frequency_penalty = 0.0
        self.config.repeat_penalty = 1.0
        self.config.presence_penalty = 0.0 if self.config.mode == MODE_WORK else 1.5

    def _on_gen_setting(self) -> None:
        self._read_gen_settings()
        save_config(self.config)

    def _refresh_paths(self) -> None:
        model = resolve_model(self.config.model_path)
        server = resolve_server(self.config.server_bin)
        if model is not None:
            self.config.model_path = str(model)
        if server is not None:
            self.config.server_bin = str(server)
        self._apply_sampling()
        save_config(self.config)
        self._update_model_label()
        self._update_memory_button()

    def _update_model_label(self) -> None:
        # The headline now shows the conversation, not the model filename.
        # This hook purely refreshes setup-bar state (called after path changes).
        self._update_title_label()
        self._update_ready_ui()

    def _set_server_state(self, state: str, detail: str | None = None) -> None:
        colors = {
            "ready": READY_OK, "loading": READY_WAIT,
            "error": READY_ERR, "stopped": MUTED,
        }
        pill_bg = {
            "ready": ACCENT_SOFT, "loading": ACCENT_SOFT,
            "error": ACCENT_SOFT, "stopped": SURFACE,
        }
        labels = {"ready": "Ready", "loading": "Starting…", "error": "Not ready", "stopped": "Not ready"}
        self._server_busy = state == "loading"
        self.dot.configure(foreground=colors.get(state, MUTED))
        pill = getattr(self, "status_pill", None)
        if pill is not None:
            bg = pill_bg.get(state, SURFACE)
            pill.configure(bg=bg)
            for child in pill.winfo_children():
                child.configure(bg=bg)
                for grand in child.winfo_children():
                    grand.configure(bg=bg)
        self.server_state_var.set(labels.get(state, state))
        if detail is not None:
            self.server_detail_var.set(detail[-120:])
        self._update_ready_ui()

    # ------------------------------------------------------- server life ----

    def download_model(self) -> None:
        if getattr(self, "_downloading", False):
            self._show_notice("The model is already downloading — see the download window.",
                              "View", self._lift_download_window)
            self._lift_download_window()
            return
        name = DEFAULT_MODEL
        label, _, size = AVAILABLE_MODELS[name]
        target_dir = user_model_dir()
        needed = expected_size_bytes(name)
        if needed:
            try:
                free = shutil.disk_usage(target_dir).free
            except OSError:
                free = None
            if free is not None and free < needed:
                self._show_error(
                    f"Not enough free space: need about {size}, have {free / 1e9:.1f} GB free. "
                    f"Free up space or choose another folder in Settings.")
                return
        if not messagebox.askyesno(
            "Download Raon-1 mini",
            f"Download the recommended model to:\n{target_dir}\n\n"
            f"{label} ({size}). The download resumes if interrupted and is "
            "checksum-verified. This can take a long time on a slow connection.\n\n"
            "Continue?",
            parent=self.root,
        ):
            return
        self._downloading = True
        self._download_cancel = threading.Event()
        self._open_download_window(name)
        self.status_var.set("Downloading the model…")
        self._update_ready_ui()
        threading.Thread(
            target=self._download_worker, args=(name,), daemon=True
        ).start()

    def _open_download_window(self, name: str) -> None:
        if self._download_window is not None:
            try:
                if self._download_window.winfo_exists():
                    self._download_window.lift()
                    return
            except tk.TclError:
                pass
        win = tk.Toplevel(self.root)
        win.title("Downloading your model")
        win.geometry("460x210")
        win.resizable(False, False)
        win.transient(self.root)
        ttk.Label(win, text="Downloading Raon-1 mini", font=(self.ui_font, 13, "bold")).pack(padx=16, pady=(14, 2), anchor="w")
        ttk.Label(win, text="This is a one-time download. It stays on this computer and resumes if interrupted.",
                  wraplength=420, style="Sub.TLabel").pack(padx=16, anchor="w")
        self._dl_bar = ttk.Progressbar(win, mode="determinate", maximum=100)
        self._dl_bar.pack(fill="x", padx=16, pady=(14, 4))
        self._dl_label = ttk.Label(win, text="Starting…")
        self._dl_label.pack(padx=16, anchor="w")
        ttk.Button(win, text="Cancel download", command=self._cancel_download).pack(padx=16, pady=(12, 0), anchor="w")
        win.protocol("WM_DELETE_WINDOW", self._cancel_download)
        self._download_window = win

    def _lift_download_window(self) -> None:
        win = getattr(self, "_download_window", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.lift()
                    return
            except tk.TclError:
                pass

    def _close_download_window(self) -> None:
        win = getattr(self, "_download_window", None)
        self._download_window = None
        if win is not None:
            try:
                win.destroy()
            except tk.TclError:
                pass

    def _cancel_download(self) -> None:
        if self._download_cancel is not None:
            self._download_cancel.set()
        self.status_var.set("Cancelling download…")

    def _download_worker(self, name: str) -> None:
        def progress(done: int, total: int | None, note: str) -> None:
            pct = min(100.0, done * 100.0 / total) if total else 0.0
            self.q.put(("download_progress", pct, done, total, note))

        try:
            path = download_model(user_model_dir(), name, progress=progress,
                                  stop_requested=self._download_cancel)
        except InterruptedError:
            self.q.put(("download_cancelled", "Download cancelled. Your partial download was kept, so you can resume any time."))
            return
        except Exception as exc:
            self.q.put(("download_error", f"{type(exc).__name__}: {exc}"))
            return
        self.q.put(("download_done", str(path)))

    def _autostart(self) -> None:
        if self._shutdown or not self.config.auto_start:
            return
        if resolve_model(self.config.model_path) is None:
            self._set_server_state("error", "model not found")
            self.status_var.set("Finish setup below the message box to start chatting.")
            return
        if resolve_server(self.config.server_bin) is None:
            self._set_server_state("error", "server not found")
            self.status_var.set("Finish setup in Settings to start chatting.")
            return
        self.start_server(user_initiated=False)

    def _health(self) -> str:
        return health_check(self.config.host, int(self.config.port))

    def start_server(self, user_initiated: bool = True) -> None:
        if self.server_proc is not None and self.server_proc.poll() is None:
            return
        model = resolve_model(self.config.model_path)
        binary = resolve_server(self.config.server_bin)
        if model is None:
            self._set_server_state("error", "model not found")
            if user_initiated:
                self._show_error("No model file was found (no .gguf). "
                                 "Download the model or choose one in Settings.")
            return
        if binary is None:
            self._set_server_state("error", "server not found")
            if user_initiated:
                self._show_error("The program that runs the model (llama-server from the "
                                 "KRAFTON fork) was not found. Open Settings → Model & "
                                 "server → Build… to install it.")
            return
        self.config.model_path = str(model)
        self.config.server_bin = str(binary)
        save_config(self.config)
        self._update_model_label()
        self._want_server = True

        state = self._health()
        if state == "ok":
            self.server_owned = False
            self.server_ready = True
            self._set_server_state("ready", "existing server")
            self.start_btn.configure(text="Stop server")
            self.status_var.set("Connected to an existing llama-server.")
            return
        if state == "loading":
            self.server_owned = False
            self.server_ready = False
            self._set_server_state("loading", "connecting…")
            self.start_btn.configure(text="Stop server")
            threading.Thread(target=self._wait_for_server, args=(False,), daemon=True).start()
            return

        if state == "other" or port_in_use(self.config.host, int(self.config.port)):
            new_port = find_free_port(self.config.host, int(self.config.port) + 1)
            if new_port is None:
                if user_initiated:
                    self._show_error(
                        f"Port {self.config.port} is in use and no nearby free port was found.")
                return
            old_port = self.config.port
            self.config.port = new_port
            save_config(self.config)
            self._show_notice(
                f"Port {old_port} was busy, so Raonix is using port {new_port} instead.")

        cmd = [
            str(binary), "-m", str(model),
            "--host", self.config.host, "--port", str(int(self.config.port)),
            "-c", str(int(self.config.ctx_size)), "-t", str(int(self.config.threads)),
            "-ngl", str(int(self.config.gpu_layers)), "--parallel", "1",
            "--alias", "raon-1-mini", "--jinja", "--no-webui",
            "--reasoning-format", "auto",
        ]
        extra = self.config.extra_server_args.strip()
        if extra:
            try:
                cmd.extend(shlex.split(extra))
            except ValueError as exc:
                self._show_error(f"Invalid extra server arguments: {exc}")
                return

        self.server_log.clear()
        self.last_server_error = None
        self._set_server_state("loading", "starting…")
        self.start_btn.configure(text="Stop server")
        self.status_var.set("Starting llama-server…")
        self._append_log("$ " + shlex.join(cmd))
        env = os.environ.copy()
        lib_path = str(binary.parent)
        if os.name == "nt":
            env["PATH"] = lib_path + os.pathsep + env.get("PATH", "")
        else:
            if env.get("LD_LIBRARY_PATH"):
                env["LD_LIBRARY_PATH"] = lib_path + ":" + env["LD_LIBRARY_PATH"]
            else:
                env["LD_LIBRARY_PATH"] = lib_path
            if sys.platform == "darwin":
                if env.get("DYLD_LIBRARY_PATH"):
                    env["DYLD_LIBRARY_PATH"] = lib_path + ":" + env["DYLD_LIBRARY_PATH"]
                else:
                    env["DYLD_LIBRARY_PATH"] = lib_path
        popen_kwargs = dict(
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            cwd=str(binary.parent), env=env,
        )
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            popen_kwargs["start_new_session"] = True
        try:
            self.server_proc = subprocess.Popen(cmd, **popen_kwargs)
        except OSError as exc:
            self.server_proc = None
            self._set_server_state("error", "failed to launch")
            self._show_error(f"Could not start the model program: {exc}")
            return
        self.server_owned = True
        proc = self.server_proc
        threading.Thread(target=self._server_reader, args=(proc,), daemon=True).start()
        threading.Thread(target=self._wait_for_server, args=(True,), daemon=True).start()

    def _server_reader(self, proc: subprocess.Popen) -> None:
        try:
            if proc.stdout is not None:
                for line in proc.stdout:
                    self.q.put(("server_log", strip_ansi(line.rstrip("\r\n"))))
        finally:
            code = proc.poll()
            if code is None:
                try:
                    code = proc.wait(timeout=2)
                except (subprocess.TimeoutExpired, OSError):
                    code = -1
            self.q.put(("server_exit", proc, code))

    def _wait_for_server(self, owned: bool) -> None:
        started = time.monotonic()
        last_report = -10
        while not self._shutdown:
            if owned and self.server_proc is not None and self.server_proc.poll() is not None:
                self.q.put(("server_failed", "The server exited before it became ready."))
                return
            if self._health() == "ok":
                self.q.put(("server_ready", owned))
                return
            elapsed = int(time.monotonic() - started)
            if elapsed - last_report >= 5:
                last_report = elapsed
                self.q.put((
                    "status",
                    f"Loading the model… {elapsed}s (the first start can take a while)",
                ))
            if elapsed > 3600:
                self.q.put(("server_failed", "Timed out after 60 minutes waiting for the server."))
                return
            time.sleep(2)

    def stop_server(self, quiet: bool = False) -> None:
        self.stop_generation()
        self._want_server = False
        proc = self.server_proc
        owned = self.server_owned
        self._stopping = True
        self.server_ready = False
        self.server_proc = None
        if proc is not None:
            try:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
            except OSError:
                pass
        self.server_owned = False
        self.gpu_backend = None
        self.gpu_var.set("")
        if owned:
            self._set_server_state("stopped", "server stopped")
            if not quiet:
                self.status_var.set("Server stopped.")
        else:
            self._set_server_state("stopped", "disconnected")
            if not quiet:
                self.status_var.set("Disconnected from external server.")
        self.start_btn.configure(text="Start server")
        self._stopping = False

    def toggle_server(self) -> None:
        if self.server_ready or self.server_proc is not None or self._server_busy:
            self.stop_server()
        else:
            self.start_server(user_initiated=True)

    def restart_server(self) -> None:
        self.stop_server(quiet=True)
        self.root.after(600, lambda: self.start_server(user_initiated=True))

    # --------------------------------------------------------------- log ----

    def show_log(self) -> None:
        if self.log_window is not None and self.log_window.winfo_exists():
            self.log_window.lift()
            return
        win = tk.Toplevel(self.root)
        win.title("Model activity log")
        win.geometry("940x520")
        frame = ttk.Frame(win, padding=6)
        frame.pack(fill="both", expand=True)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        text = tk.Text(
            frame, wrap="none", font=(self.mono_font, 9), state="disabled",
            bg="#111827", fg="#d1d5db", insertbackground="#d1d5db",
        )
        text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        text.configure(yscrollcommand=scroll.set)
        text.configure(state="normal")
        if self.server_log:
            text.insert("end", "\n".join(self.server_log) + "\n")
        else:
            text.insert("end", "Nothing here yet.\n\nStart the local model from the Server menu "
                               "and its activity will appear here.\n")
        text.configure(state="disabled")
        text.see("end")
        ttk.Button(win, text="Close", command=self._close_log).pack(pady=(0, 8))
        self.log_window = win
        self.log_text = text
        win.protocol("WM_DELETE_WINDOW", self._close_log)

    def _close_log(self) -> None:
        if self.log_window is not None:
            try:
                self.log_window.destroy()
            except tk.TclError:
                pass
        self.log_window = None
        self.log_text = None

    def _append_log(self, line: str) -> None:
        if self.log_text is None:
            return
        try:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        except tk.TclError:
            self.log_text = None

    # ------------------------------------------------------------- memory ---

    def _update_memory_button(self) -> None:
        if hasattr(self, "memory_btn"):
            self.memory_btn.configure(text=f"Memory · {self.memory.count()}")

    def show_memory(self) -> None:
        if self.memory_window is not None and self.memory_window.winfo_exists():
            self.memory_window.lift()
            return
        self.memory_window = MemoryDialog(self)

    def _close_memory(self) -> None:
        self.memory_window = None

    # ------------------------------------------------------------- events ---

    def _pump(self) -> None:
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                self._handle(msg)
            except tk.TclError:
                return
            except Exception as exc:  # keep the GUI alive on unexpected events
                print(f"raonix: event error: {exc}", file=sys.stderr)
        if self._stream_dirty and self.generating:
            self._stream_dirty = False
            try:
                self._redraw_stream()
            except tk.TclError:
                return
        # Surface silent save failures instead of losing user data quietly.
        save_msg = SAVE_ERROR.get("message")
        if save_msg:
            SAVE_ERROR["message"] = None
            self._show_notice(save_msg + " Your other work is unaffected — check disk space/permissions.")
        # Live elapsed timer while a reply (especially a Work agent run) is
        # in flight, so a long step never looks like a frozen app.
        if self.generating and self._gen_started_at:
            elapsed = int(time.monotonic() - self._gen_started_at)
            if elapsed != self._last_elapsed_shown:
                self._last_elapsed_shown = elapsed
                base = self._gen_status_base or "Working…"
                self.status_var.set(f"{base} · {elapsed}s")
        if not self._shutdown:
            self.root.after(60, self._pump)

    def _handle(self, msg) -> None:
        kind = msg[0]
        if kind == "server_log":
            line = msg[1]
            if not line:
                return
            self.server_log.append(line)
            self._append_log(line)
            if not self.server_ready:
                self.server_detail_var.set(line[-120:])
            low = line.lower()
            if "error" in low or "failed" in low or "unknown model architecture" in low:
                self.last_server_error = line
            # Detect which GPU backend the server was compiled with so we can
            # tell the user whether their integrated GPU is being used.
            if self.gpu_backend is None:
                for token, label in (
                    ("metal", "Metal (Apple/Intel Mac GPU)"),
                    ("opencl", "OpenCL (Intel/AMD integrated GPU)"),
                    ("sycl", "SYCL (Intel GPU)"),
                    ("hip", "HIP (AMD GPU)"),
                    ("cuda", "CUDA (NVIDIA GPU)"),
                ):
                    if token in low:
                        self.gpu_backend = label
                        break
        elif kind == "server_ready":
            if not self._want_server:
                return
            owned = bool(msg[1])
            self.server_ready = True
            self.server_owned = owned
            detail = "local model" if owned else "existing server"
            self._set_server_state("ready", detail)
            if self.gpu_backend:
                self.gpu_var.set(f"GPU: {self.gpu_backend}")
            self.start_btn.configure(text="Stop server")
            self.status_var.set("Ready. Type a message.")
            self._update_ready_ui()
            self._sync_composer()
            if not self.history:
                self._render_all()
            self.input.focus_set()
        elif kind == "server_exit":
            proc, code = msg[1], msg[2]
            if proc is not self.server_proc or self._stopping:
                return
            self._want_server = False
            self.server_proc = None
            self.server_ready = False
            self.gpu_backend = None
            self.gpu_var.set("")
            self._set_server_state("error", f"exited ({code})")
            self.start_btn.configure(text="Start server")
            self._show_error(
                f"The local model program closed unexpectedly (exit {code}). "
                "You can start it again from the setup bar.")
        elif kind == "server_failed":
            self._want_server = False
            self.server_ready = False
            if self.server_proc is not None:
                try:
                    self.server_proc.terminate()
                except OSError:
                    pass
                self.server_proc = None
            self._set_server_state("error", "server failed")
            self.start_btn.configure(text="Start server")
            detail = self.last_server_error or msg[1]
            self._show_error(detail)
        elif kind == "status":
            if not self.generating:
                self.status_var.set(msg[1])
        elif kind == "delta":
            self._handle_delta(msg[1], msg[2])
        elif kind == "agent_status":
            self._gen_status_base = msg[1]
            self.status_var.set(msg[1])
        elif kind == "agent_approval":
            self._handle_agent_approval(msg[1], msg[2], msg[3])
        elif kind == "download_progress":
            pct, done, total, note = msg[1], msg[2], msg[3], msg[4]
            label = f"{pct:.0f}% · {done / 1e9:.2f} GB"
            if total:
                label += f" of {total / 1e9:.2f} GB"
            if note == "verifying":
                label += " · Checking the download…"
            self.status_var.set(f"Downloading your model · {label}")
            bar = getattr(self, "_dl_bar", None)
            if bar is not None:
                try:
                    bar.configure(value=pct)
                except tk.TclError:
                    pass
            lbl = getattr(self, "_dl_label", None)
            if lbl is not None:
                try:
                    lbl.configure(text=label)
                except tk.TclError:
                    pass
        elif kind == "download_done":
            self._downloading = False
            self._close_download_window()
            self.config.model_path = msg[1]
            save_config(self.config)
            self._refresh_paths()
            self.download_btn.configure(state="normal", text="Download model")
            self.status_var.set("Model downloaded. Starting it up…")
            self.start_server(user_initiated=False)
        elif kind == "download_cancelled":
            self._downloading = False
            self._close_download_window()
            self.download_btn.configure(state="normal", text="Download model")
            self._show_notice(msg[1], "Resume", self.download_model)
            self._update_ready_ui()
        elif kind == "download_error":
            self._downloading = False
            self._close_download_window()
            self.download_btn.configure(state="normal", text="Download model")
            self._show_error(msg[1], retry=self.download_model)
            self._update_ready_ui()
        elif kind == "agent_tool":
            self._append_tool_line(f"⚙  {msg[1]}  {msg[2]}".rstrip(), "tool")
        elif kind == "agent_tool_result":
            mark = "✓" if msg[2] else "✗"
            preview = " ".join(str(msg[3]).split())[:160]
            self._append_tool_line(f"   {mark}  {preview}", "tool_ok" if msg[2] else "tool_err")
        elif kind == "session_title":
            self._apply_session_title(msg[1], msg[2])
        elif kind == "chat_done":
            self._handle_chat_done(msg[1], bool(msg[2]))
        elif kind == "chat_error":
            self._handle_chat_error(msg[1])
        elif kind == "build_log":
            self._append_log(msg[1])
        elif kind == "build_done":
            self.building = False
            self.config.server_bin = msg[1]
            save_config(self.config)
            self._refresh_paths()
            self._show_notice("The model program was installed and selected automatically.",
                              "Start model", lambda: self.start_server(user_initiated=True))
        elif kind == "build_error":
            self.building = False
            self._show_error(msg[1])

    # --------------------------------------------------------------- chat ----

    def send(self) -> None:
        if self.generating:
            return
        text = self.input_editor.get().strip()
        if not text:
            return
        if not self.server_ready:
            self._show_notice("Your message is kept as a draft. Finish setup "
                              "in the bar below, then press Send again.")
            self._update_ready_ui()
            return
        self._read_gen_settings()
        if self.config.max_tokens > self.config.ctx_size:
            self._show_notice(
                f"Max answer tokens ({self.config.max_tokens}) is larger than the "
                f"context size ({self.config.ctx_size}). Fix it in Settings → Advanced.")
            return
        self._session_new_memories = []
        self._tool_log = []
        if self.config.auto_memory:
            if not getattr(self.config, "auto_memory_prompted", False):
                candidates = [f for f in extract_memories(text) if not self.memory.has(f)]
                self.config.auto_memory_prompted = True
                save_config(self.config)
                if candidates:
                    listing = "\n".join(f"• {fact}" for fact in candidates[:3])
                    remember = messagebox.askyesno(
                        "Remember this about you?",
                        "Raonix can remember details you mention, only on this "
                        "computer, and use them in future chats. It would save:\n\n"
                        f"{listing}\n\n"
                        "Save these? (You can review or forget them any time in Memory.)",
                        parent=self.root,
                    )
                    if remember:
                        self._session_new_memories = self.memory.observe(text, self.config.mode)
                else:
                    self._session_new_memories = self.memory.observe(text, self.config.mode)
            else:
                self._session_new_memories = self.memory.observe(text, self.config.mode)
            if self._session_new_memories:
                self._update_memory_button()
        self.input_editor.clear()
        self.history.append({"role": "user", "content": text, "ts": time.strftime("%H:%M")})
        if not getattr(self.session, "title_generated", False) and self.session.title in ("New chat", "", None):
            self.session.title = fallback_title(text)
            self.sessions.save(self.session)
            self._refresh_session_list()
            self._update_title_label()
        self._update_examples()
        # Render the just-sent user turn (name + time on separate segments).
        user_msg = self.history[-1]
        self._name_line("You", user_msg, is_rtl(text))
        self._append(text + "\n", "user")
        self._begin_assistant()
        self.generating = True
        self._gen_started_at = time.monotonic()
        self._last_elapsed_shown = -1
        self._gen_status_base = (
            "Thinking…" if self.config.reasoning_effort != "none" else "Generating…"
        )
        self._set_pet_generating(True)
        self.stop_requested.clear()
        self._sync_composer()
        self.show_reasoning_check.configure(state="disabled")
        self._set_mode_buttons_enabled(False)
        self.status_var.set(self._gen_status_base)
        host, port = self.config.host, int(self.config.port)
        if self.config.mode == MODE_WORK and getattr(self.config, "work_agent", False):
            payload = self._build_agent_payload()
            threading.Thread(
                target=self._run_agent, args=(payload, host, port), daemon=True
            ).start()
        else:
            payload = self._build_payload()
            threading.Thread(
                target=self._generate, args=(payload, host, port), daemon=True
            ).start()

    def _system_prompt(self) -> str:
        parts = [MODE_PROMPTS.get(self.config.mode, MODE_PROMPTS[MODE_CHAT])]
        parts.append(f"Current local date: {time.strftime('%Y-%m-%d')}.")
        memory = self.memory.prompt_block()
        if memory:
            parts.append(
                "Shared memory about the user. Use it naturally, and never list it "
                "or mention that you keep a memory file.\n" + memory
            )
        if self.config.system_prompt.strip():
            parts.append("Additional instructions from the user:\n" + self.config.system_prompt.strip())
        return "\n\n".join(parts)

    def _build_payload(self) -> dict:
        messages: list[dict] = [{"role": "system", "content": self._system_prompt()}]
        for message in self._trim_history():
            item = {"role": message["role"], "content": message["content"]}
            if (
                message["role"] == "assistant"
                and self.config.keep_reasoning_history
                and message.get("reasoning")
            ):
                item["reasoning_content"] = message["reasoning"]
            messages.append(item)
        payload = {
            "model": "raon-1-mini",
            "messages": messages,
            "stream": True,
            "temperature": float(self.config.temperature),
            "top_p": float(self.config.top_p),
            "top_k": int(self.config.top_k),
            "max_tokens": int(self.config.max_tokens),
            "presence_penalty": float(self.config.presence_penalty),
            "frequency_penalty": float(self.config.frequency_penalty),
            "reasoning_effort": self.config.reasoning_effort,
            "reasoning_format": "auto",
            "stream_options": {"include_usage": True},
        }
        if self.config.reasoning_budget >= 0:
            payload["reasoning_budget_tokens"] = int(self.config.reasoning_budget)
        return payload

    def _trim_history(self) -> list[dict]:
        messages = [dict(m) for m in self.history]
        budget = max(2000, int(self.config.ctx_size * 3.0))

        def used() -> int:
            return sum(
                len(m.get("content", "")) + len(m.get("reasoning", ""))
                for m in messages
            )

        while len(messages) > 1 and used() > budget:
            messages.pop(0)
            if messages and messages[0]["role"] == "assistant":
                messages.pop(0)
        return messages

    # -------------------------------------------------------- agent mode ---

    def _build_agent_payload(self) -> dict:
        memory = self.memory.prompt_block()
        system = build_agent_system_prompt(
            self._workspace_path(),
            memory_block=memory,
            extra=self.config.system_prompt.strip(),
            allow_shell=bool(getattr(self.config, "agent_allow_shell", True)),
        )
        messages: list[dict] = [{"role": "system", "content": system}]
        for message in self._trim_history():
            messages.append({
                "role": message["role"],
                "content": message.get("content", ""),
            })
        return {
            "model": "raon-1-mini",
            "messages": messages,
            "stream": False,
            "temperature": float(self.config.temperature),
            "top_p": float(self.config.top_p),
            "top_k": int(self.config.top_k),
            "max_tokens": int(self.config.max_tokens),
            "reasoning_effort": self.config.reasoning_effort,
            "reasoning_format": "auto",
        }

    @staticmethod
    def _trim_messages(messages: list[dict], budget: int = 42000) -> list[dict]:
        total = sum(len(m.get("content", "")) for m in messages)
        while len(messages) > 3 and total > budget:
            # Drop the oldest non-system exchange pair.
            messages.pop(1)
            if len(messages) > 2 and messages[1].get("role") == "assistant":
                messages.pop(1)
            total = sum(len(m.get("content", "")) for m in messages)
        return messages

    def _run_agent(self, payload: dict, host: str, port: int) -> None:
        messages = list(payload.get("messages") or [])
        body = {key: value for key, value in payload.items() if key != "messages"}
        workspace = self._workspace_path()
        try:
            self.agent_tools = AgentTools(
                workspace,
                allow_shell=bool(getattr(self.config, "agent_allow_shell", True)),
                approver=self._request_agent_approval,
            )
        except OSError as exc:
            self.q.put(("chat_error", f"Workspace error: {exc}"))
            return
        self.q.put(("agent_status", f"Agent ready in {workspace}"))
        stats: dict = {}
        final = ""
        try:
            for step in range(1, 13):
                if self.stop_requested.is_set():
                    break
                self.q.put(("agent_status", f"Agent step {step} · thinking…"))
                content, reasoning, stats = self._complete_blocking(body, messages, host, port)
                calls = parse_tool_calls(content)
                if not calls:
                    final = content
                    break
                if any(call.name == "finish" for call in calls):
                    for call in calls:
                        if call.name == "finish":
                            final = str(call.args.get("summary") or content or "Done.")
                            break
                    break
                results: list[str] = []
                for call in calls:
                    if self.stop_requested.is_set():
                        break
                    summary = self._summarize_tool_args(call.name, call.args)
                    self.q.put(("agent_tool", call.name, summary))
                    ok, result = self.agent_tools.execute(call)
                    self.q.put(("agent_tool_result", call.name, ok, result[:500]))
                    results.append(
                        f"TOOL {call.name} · {'ok' if ok else 'failed'}\n{result}"
                    )
                messages.append({"role": "assistant", "content": content})
                messages.append({
                    "role": "user",
                    "content": "Tool results:\n\n" + "\n\n".join(results),
                })
                messages = self._trim_messages(messages)
            if self.stop_requested.is_set():
                final = final or self._stream.get("content", "")
            if not final:
                final = (
                    "I reached the 12-step limit before finishing. "
                    "Tell me to continue and I will keep going."
                )
            # Deliver honestly and at once: the work above already happened
            # live (tool lines + elapsed timer); replaying it character by
            # character only pretended to stream.
            if reasoning and self.config.show_reasoning and not self.stop_requested.is_set():
                self.q.put(("delta", "reasoning", reasoning))
            if final and not self.stop_requested.is_set():
                self.q.put(("delta", "content", final))
            self.q.put(("chat_done", stats, self.stop_requested.is_set()))
        except urllib.error.HTTPError as exc:
            try:
                body_text = exc.read().decode("utf-8", "replace")
            except OSError:
                body_text = ""
            self.q.put(("chat_error", f"HTTP {exc.code}: {body_text[:1200]}"))
        except Exception as exc:
            self.q.put(("chat_error", f"{type(exc).__name__}: {exc}"))

    @staticmethod
    def _chunks(text: str, size: int = 24):
        for index in range(0, len(text), size):
            yield text[index:index + size]

    @staticmethod
    def _summarize_tool_args(name: str, args: dict) -> str:
        parts = []
        for key in ("path", "src", "dst", "pattern", "command", "summary"):
            value = args.get(key)
            if value:
                text = str(value).replace("\n", " ")
                parts.append(text[:80])
        return " · ".join(parts)

    def _complete_blocking(self, body: dict, messages: list[dict],
                           host: str, port: int) -> tuple[str, str, dict]:
        url = f"http://{host}:{port}/v1/chat/completions"
        request_body = dict(body)
        request_body["messages"] = messages
        request_body["stream"] = False
        data = json.dumps(request_body).encode("utf-8")
        request = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Content-Type": "application/json"},
        )
        response = urllib.request.urlopen(request, timeout=600)
        # Register so Stop can close this socket mid-request (agent steps).
        with self._resp_lock:
            self._active_resp = response
        try:
            with response:
                raw = response.read().decode("utf-8", "replace")
        finally:
            with self._resp_lock:
                if self._active_resp is response:
                    self._active_resp = None
        obj = json.loads(raw)
        if obj.get("error"):
            error = obj["error"]
            message = error.get("message") if isinstance(error, dict) else str(error)
            raise RuntimeError(message or "server returned an error")
        choices = obj.get("choices") or []
        message = (choices[0].get("message") if choices else {}) or {}
        content = message.get("content") or ""
        reasoning = message.get("reasoning_content") or message.get("reasoning") or ""
        stats: dict = {}
        usage = obj.get("usage") or {}
        if usage:
            stats["prompt_n"] = usage.get("prompt_tokens")
            stats["predicted_n"] = usage.get("completion_tokens")
        timings = obj.get("timings") or {}
        if timings:
            stats["prompt_n"] = timings.get("prompt_n", stats.get("prompt_n"))
            stats["predicted_n"] = timings.get("predicted_n", stats.get("predicted_n"))
            stats["tok_s"] = timings.get("predicted_per_second", stats.get("tok_s"))
        return content, reasoning, stats

    # ------------------------------------------------------ AI session name --

    def _maybe_generate_title(self) -> None:
        session = getattr(self, "session", None)
        if session is None or session.title_generated:
            return
        if session.id in self._title_pending:
            return
        first = next(
            (m.get("content", "") for m in session.messages if m.get("role") == "user"),
            "",
        )
        if not first.strip():
            return
        self._title_pending.add(session.id)
        threading.Thread(
            target=self._generate_title,
            args=(session.id, first),
            daemon=True,
        ).start()

    def _generate_title(self, session_id: str, first_message: str) -> None:
        prompt = (
            "Write a short title for this conversation. Reply with the title only, "
            "2 to 6 words, no quotes, no period.\n\nFirst message:\n"
            + first_message.strip()[:600]
        )
        body = {
            "model": "raon-1-mini",
            "messages": [
                {"role": "system", "content": "You write concise conversation titles."},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "temperature": 0.3,
            "top_p": 0.9,
            "top_k": 20,
            "max_tokens": 24,
            "reasoning_effort": "none",
            "reasoning_format": "auto",
        }
        try:
            content, _, _ = self._complete_blocking(
                body, body["messages"], self.config.host, int(self.config.port)
            )
        except Exception:
            content = ""
        finally:
            self._title_pending.discard(session_id)
        if content.strip():
            self.q.put(("session_title", session_id, content))

    def _generate(self, payload: dict, host: str, port: int) -> None:
        url = f"http://{host}:{port}/v1/chat/completions"
        stats: dict = {}
        response = None
        try:
            data = json.dumps(payload).encode("utf-8")
            request = urllib.request.Request(
                url, data=data, method="POST",
                headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            )
            response = urllib.request.urlopen(request, timeout=600)
            with self._resp_lock:
                self._active_resp = response
            for raw in response:
                if self.stop_requested.is_set():
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line or line.startswith(":") or not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break
                try:
                    obj = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("error"):
                    error = obj["error"]
                    message = error.get("message") if isinstance(error, dict) else str(error)
                    self.q.put(("chat_error", message or "server returned an error"))
                    return
                choices = obj.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    reasoning = delta.get("reasoning_content") or delta.get("reasoning")
                    content = delta.get("content")
                    if reasoning:
                        self.q.put(("delta", "reasoning", reasoning))
                    if content:
                        self.q.put(("delta", "content", content))
                timings = obj.get("timings")
                if isinstance(timings, dict) and timings:
                    stats["prompt_n"] = timings.get("prompt_n", stats.get("prompt_n"))
                    stats["predicted_n"] = timings.get("predicted_n", stats.get("predicted_n"))
                    stats["tok_s"] = timings.get("predicted_per_second", stats.get("tok_s"))
                    try:
                        stats["total_s"] = (
                            float(timings.get("prompt_ms", 0))
                            + float(timings.get("predicted_ms", 0))
                        ) / 1000.0
                    except (TypeError, ValueError):
                        pass
                usage = obj.get("usage")
                if isinstance(usage, dict) and usage:
                    stats["prompt_n"] = usage.get("prompt_tokens", stats.get("prompt_n"))
                    stats["predicted_n"] = usage.get("completion_tokens", stats.get("predicted_n"))
            if not stats.get("tok_s") and stats.get("predicted_n") and stats.get("total_s"):
                try:
                    stats["tok_s"] = stats["predicted_n"] / stats["total_s"]
                except ZeroDivisionError:
                    pass
            self.q.put(("chat_done", stats, self.stop_requested.is_set()))
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8", "replace")
            except OSError:
                body = ""
            if self.stop_requested.is_set():
                self.q.put(("chat_done", stats, True))
            else:
                self.q.put(("chat_error", f"HTTP {exc.code}: {body[:1200]}"))
        except Exception as exc:  # network errors, closed socket on Stop, etc.
            if self.stop_requested.is_set():
                self.q.put(("chat_done", stats, True))
            else:
                self.q.put(("chat_error", f"{type(exc).__name__}: {exc}"))
        finally:
            with self._resp_lock:
                self._active_resp = None
            if response is not None:
                try:
                    response.close()
                except OSError:
                    pass

    def _handle_delta(self, kind: str, text: str) -> None:
        if not self.generating or not text:
            return
        if kind == "reasoning":
            self._stream["reasoning"] += text
        elif kind == "content":
            self._stream["content"] += text
        self._stream_dirty = True

    def _undo_memories(self, facts: list[str]) -> None:
        wanted = set(facts)
        indices = [i for i, e in enumerate(self.memory.entries) if e.get("text") in wanted]
        if indices:
            self.memory.remove(indices)
            self._update_memory_button()
        self._show_notice("Memory undone — those details were removed.")

    def _handle_chat_done(self, stats: dict, stopped: bool) -> None:
        if not self.generating:
            return
        content = self._stream.get("content", "")
        reasoning = self._stream.get("reasoning", "")
        self._stream_dirty = False
        no_output_restore = None
        if not content.strip() and not reasoning.strip():
            # Same rule as a generation error: nothing half-saved, prompt
            # restored as a draft with a working Try again.
            if self.history and self.history[-1].get("role") == "user":
                no_output_restore = self.history.pop()["content"]
            meta = ""
        else:
            if self._gen_started_at and not stats.get("total_s"):
                stats = dict(stats)
                stats["total_s"] = time.monotonic() - self._gen_started_at
            meta = self._format_stats(stats, stopped)
            self.history.append({
                "role": "assistant",
                "content": content,
                "reasoning": reasoning,
                "meta": meta,
                "ts": time.strftime("%H:%M"),
                "tools": list(getattr(self, "_tool_log", [])),
            })
            self._render_all()
            self._save_session()
            self._refresh_session_list()
        self.generating = False
        self._gen_started_at = None
        self._gen_status_base = ""
        self._set_pet_generating(False)
        self._sync_composer()
        self.show_reasoning_check.configure(state="normal")
        self._set_mode_buttons_enabled(True)
        self._update_mode_buttons()
        self.stats_var.set(meta)
        if no_output_restore is not None:
            self._render_all()
            self._save_session()
            self._update_examples()
            if not self.input_editor.get().strip():
                self.input_editor.set_text(no_output_restore)
            self._show_notice("The model returned no output. Your message is back in the box.",
                              "Try again", lambda: self.send())
        elif self._session_new_memories:
            facts = list(self._session_new_memories)
            self._session_new_memories = []
            preview = facts[0] if len(facts) == 1 else f"{len(facts)} details"
            self._show_notice(
                f"Saved to memory: {preview}", "Undo",
                lambda fs=facts: self._undo_memories(fs))
            self.status_var.set("Ready.")
        else:
            self.status_var.set("Stopped." if stopped else "Ready.")
        self.input.focus_set()
        if not stopped:
            self._maybe_generate_title()
        if self._pending_new_chat:
            self._pending_new_chat = False
            self.root.after(10, self.new_chat)

    def _handle_chat_error(self, message: str) -> None:
        if not self.generating:
            return
        self.generating = False
        self._gen_started_at = None
        self._gen_status_base = ""
        self._set_pet_generating(False)
        self._stream_dirty = False
        self._sync_composer()
        self.show_reasoning_check.configure(state="normal")
        self._set_mode_buttons_enabled(True)
        self._update_mode_buttons()
        self.stats_var.set("")
        if self._pending_new_chat:
            self._pending_new_chat = False
            self.new_chat()
            return
        restore = ""
        if self.history and self.history[-1]["role"] == "user":
            restore = self.history.pop()["content"]
        self._save_session()
        self._render_all()
        self._update_examples()
        self._refresh_session_list()
        existing = self.input_editor.get()
        if not existing.strip() and restore:
            self.input_editor.set_text(restore)
        if restore:
            self._show_error(message, retry=lambda: self.send())
        else:
            self._show_error(message)

    @staticmethod
    def _format_stats(stats: dict, stopped: bool) -> str:
        # People-facing meta only (duration / stopped). Token counts and
        # speeds stay in the stats var / log, not under every reply.
        parts: list[str] = []
        if stopped:
            parts.append("stopped")
        total_s = stats.get("total_s")
        if total_s:
            parts.append(f"{float(total_s):.0f}s")
        return " · ".join(parts)

    def stop_generation(self) -> None:
        if not self.generating:
            return
        self.stop_requested.set()
        self.status_var.set("Stopping…")
        with self._resp_lock:
            response = self._active_resp
        if response is not None:
            try:
                response.close()
            except OSError:
                pass

    def new_chat(self) -> None:
        if self.generating:
            self._pending_new_chat = True
            self.stop_generation()
            return
        current = getattr(self, "session", None)
        if current is not None and not current.is_empty:
            self._save_session()
        if current is None or not current.is_empty:
            self.session = self.sessions.create(self.config.mode)
            self.config.last_session_id = self.session.id
            save_config(self.config)
        self.history = self.session.messages
        self.histories[self.config.mode] = self.history
        self._session_new_memories = []
        self._tool_log = []
        self._stream = self._blank_stream()
        self._render_all()
        self._update_examples()
        self._refresh_session_list()
        self._update_title_label()
        self._sync_composer()
        self._hide_notice()
        self.stats_var.set("")
        mode_label = MODE_LABELS.get(self.config.mode, "Chat")
        self.status_var.set(f"New {mode_label} conversation. Memory is kept.")
        self.input.focus_set()

    def export_chat(self) -> None:
        if not self.history:
            self._show_notice("There's no conversation to export yet.")
            return
        path = filedialog.asksaveasfilename(
            title="Export chat",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("Text", "*.txt")],
            initialfile="raonix-chat.md",
        )
        if not path:
            return
        include_thinking = messagebox.askyesnocancel(
            "Include thinking?",
            "Should the exported file include Raonix's private thinking "
            "for each reply?\n\nYes — include thinking\nNo — answers only (recommended)\nCancel — don't export",
            parent=self.root,
        )
        if include_thinking is None:
            return
        lines = [
            "# Raonix chat",
            "",
            f"- Exported: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"- Mode: `{MODE_LABELS.get(self.config.mode, 'Chat')}`",
            "",
        ]
        for message in self.history:
            if message["role"] == "user":
                lines.extend(["## You", "", message["content"], ""])
            else:
                lines.extend(["## Raonix", ""])
                if include_thinking and message.get("reasoning"):
                    lines.extend([
                        "<details><summary>Thinking</summary>",
                        "",
                        message["reasoning"],
                        "",
                        "</details>",
                        "",
                    ])
                lines.extend([message["content"], ""])
                if message.get("meta"):
                    lines.extend([f"_{message['meta']}_", ""])
        try:
            Path(path).write_text("\n".join(lines), encoding="utf-8")
        except OSError as exc:
            self._show_error(f"Export failed: {exc}")
            return
        self._show_notice(f"Exported to {path}")

    def on_close(self) -> None:
        if self.generating:
            if not messagebox.askyesno("Quit", "A response is still generating. Quit anyway?"):
                return
        self._shutdown = True
        if getattr(self, "_downloading", False):
            self._cancel_download()
        self.stop_generation()
        if self._build_proc is not None:
            try:
                self._build_proc.terminate()
            except OSError:
                pass
        if self.server_owned:
            self.stop_server(quiet=True)
        try:
            self._read_gen_settings()
            self._save_session()
            self.config.window_geometry = self.root.geometry()
            self._finish_onboarding()
            save_config(self.config)
        except tk.TclError:
            pass
        self.root.destroy()

    # ------------------------------------------------------- app actions ----

    def open_settings(self) -> None:
        existing = getattr(self, "settings_window", None)
        if existing is not None and existing.winfo_exists():
            existing.lift()
            return
        self.settings_window = SettingsDialog(self)

    def apply_settings(self, values: dict) -> None:
        old_theme = getattr(self.config, "theme", "system")
        old = (
            self.config.model_path, self.config.server_bin, self.config.host,
            int(self.config.port), int(self.config.ctx_size), int(self.config.threads),
            int(self.config.gpu_layers), self.config.extra_server_args,
        )
        for key, value in values.items():
            setattr(self.config, key, value)
        save_config(self.config)
        self._refresh_paths()
        new = (
            self.config.model_path, self.config.server_bin, self.config.host,
            int(self.config.port), int(self.config.ctx_size), int(self.config.threads),
            int(self.config.gpu_layers), self.config.extra_server_args,
        )
        if old != new and (self.server_ready or self.server_proc is not None):
            if messagebox.askyesno(
                "Restart the local model?",
                "Some settings changed. Restart the local model now to apply them?",
                parent=self.root,
            ):
                self.restart_server()
        elif old != new:
            self.status_var.set("Settings saved. Start the model when you're ready.")
        self._toggle_pet_visibility()
        if getattr(self.config, "theme", "system") != old_theme:
            self._show_notice("Appearance will change the next time you open Raonix.")

    def build_server(self) -> None:
        if self.building:
            self._show_notice("The model program is already being installed. See the Server log for progress.")
            return
        if self.server_proc is not None:
            self._show_notice("Stop the local model first (Server menu), then build.")
            return
        if not messagebox.askyesno(
            "Build llama-server",
            "This will clone the KRAFTON llama.cpp fork (raon-1-mini branch) into "
            f"{Path.home() / 'llama.cpp-raon-mini'} and build llama-server.\n\n"
            "It needs git, cmake and a C++ compiler, and can take several minutes. Continue?",
        ):
            return
        self.building = True
        self.show_log()
        self.status_var.set("Building llama-server…")
        self._append_log("=== Building llama-server from the KRAFTON fork ===")
        threading.Thread(target=self._build_worker, daemon=True).start()

    def _build_worker(self) -> None:
        destination = Path.home() / "llama.cpp-raon-mini"
        try:
            if shutil.which("git") is None:
                raise RuntimeError("git was not found in PATH.")
            if shutil.which("cmake") is None:
                raise RuntimeError("cmake was not found in PATH.")
            if not (destination / ".git").exists():
                if destination.exists() and any(destination.iterdir()):
                    raise RuntimeError(
                        f"{destination} exists but is not a git checkout. Move it away first."
                    )
                self._run_build_cmd([
                    "git", "clone", "--branch", FORK_BRANCH, "--depth", "1",
                    FORK_URL, str(destination),
                ], cwd=None)
            self._run_build_cmd([
                "cmake", "-S", str(destination), "-B", str(destination / "build"),
                "-DCMAKE_BUILD_TYPE=Release", "-DLLAMA_CURL=OFF",
                "-DLLAMA_BUILD_TESTS=OFF", "-DLLAMA_BUILD_EXAMPLES=OFF",
                "-DLLAMA_BUILD_SERVER=ON",
            ], cwd=destination)
            self._run_build_cmd([
                "cmake", "--build", str(destination / "build"),
                "-j", str(max(1, os.cpu_count() or 4)), "--target", "llama-server",
            ], cwd=destination)
            binary = destination / "build" / "bin" / "llama-server"
            if not binary.is_file():
                raise RuntimeError("Build finished, but build/bin/llama-server was not found.")
            self.q.put(("build_done", str(binary)))
        except Exception as exc:
            self.q.put(("build_error", str(exc)))

    def _run_build_cmd(self, cmd: list[str], cwd: Path | None) -> None:
        self.q.put(("build_log", "$ " + shlex.join(cmd)))
        process = subprocess.Popen(
            cmd, cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
        self._build_proc = process
        try:
            if process.stdout is not None:
                for line in process.stdout:
                    self.q.put(("build_log", strip_ansi(line.rstrip("\r\n"))))
            code = process.wait()
        finally:
            self._build_proc = None
        if code != 0:
            raise RuntimeError(f"Command failed with exit code {code}: {shlex.join(cmd)}")

    # --------------------------------------------------------------- help ----

    def show_help(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Raonix — setup & help")
        win.geometry("860x640")
        frame = ttk.Frame(win, padding=10)
        frame.pack(fill="both", expand=True)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        text = tk.Text(
            frame, wrap="word", padx=14, pady=12, font=(self.ui_font, 10),
            relief="flat", bg=CARD, fg=INK,
        )
        text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        text.configure(yscrollcommand=scroll.set)
        text.insert("1.0", self._help_text())
        text.configure(state="disabled")
        buttons = ttk.Frame(win, padding=(10, 0, 10, 10))
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")

    def _help_text(self) -> str:
        model = resolve_model(self.config.model_path)
        model_name = model.name if model else "(none selected)"
        return f"""Raonix — a private AI assistant on your computer

Chat and Work
  Chat is for everyday questions and conversation. Work is for code, writing,
  and planning. Both share one memory, so Raonix can remember things you ask
  it to remember in both. Switching mode mid-conversation asks whether to
  continue the same chat or start a new one.

First run
  A short welcome tour explains the app the first time you launch it. It also
  stays available from Help -> Guided tour.

Your conversations
  Chats save automatically in the sidebar on the left. Click one to reopen
  it. Search looks through titles and message text. Use the ⋯ button on a
  chat to rename or delete it (right-click works too). A chat only appears
  in the list once it has its first message.

Letting Raonix use tools (Work mode)
  This is off by default. If you turn it on, Raonix can read and change
  files and run commands inside one workspace folder you choose with the
  “Workspace” link under the message box. Raonix asks for your OK before
  every change or command, and shows each result in the chat. Turn it off
  any time with the same checkbox. Starting the model program is handled
  for you — see the setup bar below the message box if anything is missing.

Replies
  Answers are formatted with headings, lists, tables, and code blocks.
  Links in replies open in your browser. Use Copy under a reply to copy it,
  or Retry to generate that answer again.

Your model
  {model_name}
  Raonix runs the Raon-1 mini model entirely on your computer — no account
  and nothing is uploaded. The first setup downloads it once (about 16 GB)
  and installs the small program that runs it. After that, starting Raonix
  just starts the model in the background.

Thinking time (Reasoning)
  Pick how long Raonix thinks before answering: None (fastest), Low, Medium,
  High (the default), XHigh, or Max (slowest, most thorough). Higher levels
  usually give better answers to hard questions but take longer. You can
  hide the thinking text itself with “Show thinking”.

Memory and privacy
  Raonix asks before remembering personal details, and shows an Undo button
  when it saves one. Open Memory (sidebar) to see, add, or forget anything
  it knows; you can also turn automatic remembering off there. Memory and
  chats are stored only on this computer, as plain files — so anyone who
  can sign in to this computer account could read them. Nothing is uploaded.
  When you export a chat, Raonix asks whether to include thinking text;
  answers-only is the default.

Persian and Arabic
  Persian and Arabic messages are displayed right-to-left and shaped
  correctly, including mixed-language messages. Copying or exporting gives
  back normal, readable text.

If something goes wrong
  • “Not enough memory” — close some apps, or lower Context size in
    Settings → Advanced, then restart the model from the Server menu.
  • Answers keep stopping early — raise Max answer tokens in
    Settings → Advanced (thinking counts toward it), or lower Reasoning.
  • The model takes a long time to start — the first start loads a
    16 GB file from disk and can take a minute or more. The setup bar
    and the status line show progress.
  • “This model needs a different program” — the selected program can't
    read the model. In Settings → Model & server, use Build… to install
    the supported one.
  • Anything else — open the Server menu → Model activity log for lines
    you can share when asking for help.

About this app
  Raonix {APP_VERSION} is free, open-source software (MIT License), made
  independently. It is not affiliated with or endorsed by KRAFTON, Inc.
  The model, Raon-1 mini, is by KRAFTON AI (Apache License 2.0).
  Model:  https://huggingface.co/KRAFTON/Raon-1-mini-gguf
  Docs:   https://raon.krafton.ai/en/docs/reasoning
"""

    def show_about(self) -> None:
        win = tk.Toplevel(self.root)
        win.title(f"About {APP_NAME}")
        win.geometry("460x360")
        win.resizable(False, False)
        win.transient(self.root)
        win.configure(bg=CARD)
        frame = ttk.Frame(win, style="Card.TFrame", padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"Raonix {APP_VERSION}", style="Card.TLabel",
                  font=(self.ui_font, 16, "bold")).pack(anchor="w")
        ttk.Label(frame, text=APP_TAGLINE, style="Card.TLabel").pack(anchor="w", pady=(2, 10))
        ttk.Label(
            frame, style="Card.TLabel", wraplength=420, justify="left",
            text=(f"{DISCLAIMER}\n\n"
                  "Raonix is free, open-source software under the MIT License. "
                  "Raon-1 mini is used under its own licence (Apache 2.0). "
                  "Everything runs entirely on this computer — no account, "
                  "nothing uploaded."),
        ).pack(anchor="w", pady=(0, 14))
        links = [
            ("Project page & downloads", "https://github.com/Mehrsam-6767/raonix"),
            ("Report a problem", "https://github.com/Mehrsam-6767/raonix/issues"),
            ("About the Raon-1 mini model", MODEL_URL),
        ]
        for label, url in links:
            btn = tk.Button(
                frame, text=label, command=lambda u=url: webbrowser.open(u),
                bg=CARD, fg=ACCENT, activebackground=CARD, relief="flat", bd=0,
                cursor="hand2", font=(self.ui_font, 10, "underline"), anchor="w",
            )
            btn.pack(anchor="w", pady=2)
        ttk.Button(frame, text="Close", command=win.destroy).pack(anchor="e", pady=(16, 0))


class OnboardingWindow(tk.Toplevel):
    """First-run tour: a short, skippable walkthrough of the app.

    Opened automatically once (when the config has onboarding_done unset),
    and from Help -> Guided tour at any time.
    """

    def __init__(self, app) -> None:
        super().__init__(app.root)
        self.app = app
        self.title("Welcome to Raonix")
        self.geometry("580x480")
        self.resizable(False, False)
        self.transient(app.root)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())
        self._index = 0
        hero = tk.Frame(self, bg=ACCENT, height=4)
        hero.pack(fill="x")
        outer = ttk.Frame(self, style="Card.TFrame", padding=20)
        outer.pack(fill="both", expand=True)
        tk.Label(
            outer, text=f"Raonix {APP_VERSION}", bg=CARD, fg=MAGIC,
            font=(app.ui_font, 10, "bold"),
        ).pack(anchor="w")
        self.title_var = tk.StringVar()
        ttk.Label(
            outer, textvariable=self.title_var, style="Card.TLabel",
            font=(app.ui_font, 16, "bold"),
        ).pack(anchor="w", pady=(4, 0))
        self.body = tk.Label(
            outer, text="", bg=CARD, fg=INK, font=(app.ui_font, 10),
            wraplength=510, justify="left",
        )
        self.body.pack(anchor="w", pady=(10, 16))
        self.btn_frame = tk.Frame(outer, bg=CARD)
        self.btn_frame.pack(anchor="e")
        self._buttons: dict[str, tk.Button] = {}
        self._next_label: str | None = None
        self._render()
        self._focus_next()

    def _steps(self) -> list[dict]:
        model_missing = resolve_model(self.app.config.model_path) is None
        server_missing = resolve_server(self.app.config.server_bin) is None
        return build_onboarding_steps(model_missing, server_missing)

    def _render(self) -> None:
        steps = self._steps()
        step = steps[self._index]
        self.title_var.set(step["title"])
        self.body.configure(text="\n".join(step["lines"]))
        for btn in self._buttons.values():
            btn.destroy()
        self._buttons = {}
        for label, action in step["buttons"]:
            primary = action in ("next", "finish", "download_model")
            if primary:
                btn = ttk.Button(
                    self.btn_frame, text=label,
                    command=lambda a=action: self._on_action(a),
                    style="Accent.TButton" if action != "download_model" else "Magic.TButton",
                )
            else:
                btn = tk.Button(
                    self.btn_frame, text=label,
                    command=lambda a=action: self._on_action(a),
                    bg=CARD, fg=MUTED, activebackground=ACCENT_SOFT, relief="flat", bd=0,
                    cursor="hand2", font=(self.app.ui_font, 10),
                    padx=14, pady=6,
                )
            btn.pack(side="left", padx=4)
            self._buttons[label] = btn
            if action == "next":
                self._next_label = label

    def _focus_next(self) -> None:
        if not self._buttons:
            return
        label = self._next_label if self._next_label in self._buttons else next(iter(self._buttons))
        self._buttons[label].focus_set()

    def _on_action(self, action: str) -> None:
        steps = self._steps()
        if action == "next":
            if self._index < len(steps) - 1:
                self._index += 1
                self._render()
                self._focus_next()
            else:
                self._close()
        elif action in ("skip", "finish"):
            self._close()
        elif action == "download_model":
            self.app.download_model()
        elif action == "open_settings":
            self.app.open_settings()

    def _close(self) -> None:
        app = getattr(self, "app", None)
        if app is not None:
            app._finish_onboarding()
            if getattr(app, "onboarding_win", None) is self:
                app.onboarding_win = None
        self.destroy()


class MemoryDialog(tk.Toplevel):
    """Shared, persistent memory used by both Chat and Work modes."""

    def __init__(self, app: ChatApp) -> None:
        super().__init__(app.root)
        self.app = app
        self.title("Memory & privacy — Raonix")
        self.geometry("760x560")
        self.minsize(620, 460)
        self.transient(app.root)
        self.configure(bg=BG)

        outer = ttk.Frame(self, padding=14)
        outer.pack(fill="both", expand=True)
        outer.rowconfigure(2, weight=1)
        outer.columnconfigure(0, weight=1)

        ttk.Label(
            outer,
            text="Shared memory",
            font=(app.ui_font, 15, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            outer,
            text=(
                "Raonix remembers durable details you mention — your name, "
                "preferences, projects and how you like to work. One shared memory "
                "is used by both Chat and Work, and it is stored only on this computer."
            ),
            style="Sub.TLabel",
            wraplength=700,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(4, 10))

        list_frame = ttk.Frame(outer, style="Card.TFrame", padding=6)
        list_frame.grid(row=2, column=0, sticky="nsew")
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)

        self.listbox = tk.Listbox(
            list_frame, selectmode="extended", activestyle="none",
            bg=CARD, fg=INK, relief="flat", bd=0, highlightthickness=0,
            font=(app.ui_font, 10), selectbackground="#cce7e3",
            selectforeground=INK,
        )
        self.listbox.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.listbox.configure(yscrollcommand=scroll.set)

        add_row = ttk.Frame(outer)
        add_row.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        add_row.columnconfigure(0, weight=1)
        entry_frame = tk.Frame(
            add_row, bg=CARD, highlightbackground=BORDER, highlightthickness=1
        )
        entry_frame.grid(row=0, column=0, sticky="ew")
        entry_frame.columnconfigure(0, weight=1)
        self.entry = tk.Text(
            entry_frame, height=2, wrap="word", bg=CARD, fg=INK,
            insertbackground=ACCENT, relief="flat", bd=0, highlightthickness=0,
            font=(app.ui_font, 10), padx=8, pady=6,
        )
        self.entry.grid(row=0, column=0, sticky="ew")
        self.entry_editor = RTLInput(self.entry, self._add, placeholder="Add something for Raonix to remember…")
        ttk.Button(add_row, text="Add", command=self._add, style="Accent.TButton").grid(
            row=0, column=1, padx=(8, 0), sticky="ns"
        )

        actions = ttk.Frame(outer)
        actions.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(actions, text="Forget selected", command=self._forget_selected).pack(
            side="left"
        )
        ttk.Button(actions, text="Forget everything…", command=self._clear).pack(
            side="left", padx=6
        )
        ttk.Button(actions, text="Close", command=self._close).pack(side="right")

        self.auto_var = tk.BooleanVar(value=bool(app.config.auto_memory))
        ttk.Checkbutton(
            outer,
            text="Learn automatically from things I mention",
            variable=self.auto_var,
            command=self._toggle_auto,
        ).grid(row=5, column=0, sticky="w", pady=(10, 0))
        ttk.Label(
            outer,
            text=(
                f"Stored only on this computer at {MEMORY_PATH} · never uploaded. "
                "Stored unencrypted: anyone who can sign in to this computer "
                "account could read it. Right-click any message and choose "
                "“Remember selection” to save a fact."
            ),
            style="Tiny.TLabel",
            wraplength=700,
            justify="left",
        ).grid(row=6, column=0, sticky="w", pady=(4, 0))

        self._refresh()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())
        self.after(50, self.entry.focus_set)

    def _refresh(self) -> None:
        self.listbox.configure(state="normal")
        self.listbox.delete(0, "end")
        for entry in self.app.memory.entries:
            mode = "Work" if entry.get("mode") == MODE_WORK else "Chat"
            source = "auto" if entry.get("source") == "auto" else "saved"
            display = to_visual(entry["text"])[0]
            self.listbox.insert(
                "end", f"[{mode} · {source}]  {display}"
            )
        if not self.app.memory.entries:
            self.listbox.insert("end", "  Nothing saved yet. Add a detail above, or mention one in a chat.")
            self.listbox.configure(state="disabled")
        self.app._update_memory_button()

    def _add(self) -> None:
        text = self.entry_editor.get().strip()
        if not text:
            return
        if self.app.memory.add(text, source="manual", mode=self.app.config.mode):
            self.entry_editor.clear()
            self._refresh()
            self.app.status_var.set("Saved to shared memory.")
        else:
            self.app._show_notice(
                "That didn't save — memories need at least a few words and aren't duplicated.")

    def _forget_selected(self) -> None:
        selection = list(self.listbox.curselection())
        if not selection or not self.app.memory.entries:
            return
        valid = [i for i in selection if i < len(self.app.memory.entries)]
        if not valid:
            return
        if not messagebox.askyesno(
            "Forget selected",
            f"Remove {len(valid)} selected memory "
            f"{'entry' if len(valid) == 1 else 'entries'}? This cannot be undone.",
            parent=self,
        ):
            return
        self.app.memory.remove(valid)
        self._refresh()
        self.app.status_var.set("Memory updated.")

    def _clear(self) -> None:
        if not self.app.memory.entries:
            return
        if not messagebox.askyesno(
            "Forget everything",
            "Delete all shared memory? Chat and Work will both forget these details.",
            parent=self,
        ):
            return
        self.app.memory.clear()
        self._refresh()
        self.app.status_var.set("Memory cleared.")

    def _toggle_auto(self) -> None:
        self.app.config.auto_memory = bool(self.auto_var.get())
        if self.app.config.auto_memory:
            self.app.config.auto_memory_prompted = True
        save_config(self.app.config)
        self.app.status_var.set(
            "Automatic memory on." if self.app.config.auto_memory
            else "Automatic memory off."
        )

    def _close(self) -> None:
        self.app.memory_window = None
        self.destroy()


class SettingsDialog(tk.Toplevel):
    def __init__(self, app: ChatApp) -> None:
        super().__init__(app.root)
        self.app = app
        self.title("Raonix — settings")
        self.geometry("800x780")
        self.minsize(700, 660)
        self.transient(app.root)
        cfg = app.config

        self.model_var = tk.StringVar(value=cfg.model_path)
        self.server_var = tk.StringVar(value=cfg.server_bin)
        self.host_var = tk.StringVar(value=cfg.host)
        self.port_var = tk.IntVar(value=int(cfg.port))
        self.auto_var = tk.BooleanVar(value=bool(cfg.auto_start))
        self.ctx_var = tk.IntVar(value=int(cfg.ctx_size))
        self.threads_var = tk.IntVar(value=int(cfg.threads))
        self.gpu_var = tk.IntVar(value=int(cfg.gpu_layers))
        self.max_tokens_var = tk.IntVar(value=int(cfg.max_tokens))
        self.shell_var = tk.BooleanVar(value=bool(getattr(cfg, "agent_allow_shell", True)))
        self.pet_var = tk.BooleanVar(value=bool(getattr(cfg, "pet_enabled", False)))
        theme_labels = {"system": "System", "light": "Light", "dark": "Dark"}
        self.theme_var = tk.StringVar(value=theme_labels.get(getattr(cfg, "theme", "system"), "System"))

        outer = ttk.Frame(self, padding=12)
        outer.pack(fill="both", expand=True)

        server_box = ttk.LabelFrame(outer, text="Model & server", padding=10)
        server_box.pack(fill="x", pady=(0, 10))
        server_box.columnconfigure(1, weight=1)

        ttk.Label(server_box, text="Model file").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(server_box, textvariable=self.model_var).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(server_box, text="Browse…", command=self._browse_model).grid(row=0, column=2)

        ttk.Label(server_box, text="Runs the model").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(server_box, textvariable=self.server_var).grid(row=1, column=1, sticky="ew", padx=6)
        server_buttons = ttk.Frame(server_box)
        server_buttons.grid(row=1, column=2, sticky="e")
        ttk.Button(server_buttons, text="Browse…", command=self._browse_server).pack(side="left")
        ttk.Button(server_buttons, text="Build…", command=self._build_server).pack(side="left", padx=(4, 0))

        net = ttk.Frame(server_box)
        net.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(net, text="Host").pack(side="left")
        ttk.Entry(net, textvariable=self.host_var, width=14).pack(side="left", padx=(4, 14))
        ttk.Label(net, text="Port").pack(side="left")
        ttk.Spinbox(net, textvariable=self.port_var, from_=1, to=65535, width=7).pack(
            side="left", padx=(4, 0)
        )
        ttk.Checkbutton(
            server_box, text="Start the model automatically when Raonix opens",
            variable=self.auto_var,
        ).grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))

        advanced_box = ttk.LabelFrame(outer, text="Advanced (only if something is wrong)", padding=10)
        advanced_box.pack(fill="x", pady=(0, 10))
        adv_row = ttk.Frame(advanced_box)
        adv_row.pack(fill="x", pady=2)
        for label, var, lo, hi in (
            ("Context size", self.ctx_var, 4096, 262144),
            ("Threads", self.threads_var, 1, 128),
            ("GPU layers", self.gpu_var, 0, 999),
            ("Max answer tokens", self.max_tokens_var, 128, 262144),
        ):
            ttk.Label(adv_row, text=label).pack(side="left", padx=(0, 4))
            ttk.Spinbox(adv_row, textvariable=var, from_=lo, to=hi, width=9).pack(side="left", padx=(0, 14))
        ttk.Label(
            advanced_box,
            text="Lower Context size if you run out of memory. Most people never need these.",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(2, 6))
        checks = ttk.Frame(advanced_box)
        checks.pack(fill="x")
        ttk.Checkbutton(
            checks, text="Let the Agent run commands (it still asks you first)",
            variable=self.shell_var,
        ).pack(side="left")
        ttk.Checkbutton(checks, text="Show the Work pet", variable=self.pet_var).pack(side="left", padx=(16, 0))
        theme_row = ttk.Frame(advanced_box)
        theme_row.pack(anchor="w", pady=(8, 0))
        ttk.Label(theme_row, text="Appearance").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            theme_row, textvariable=self.theme_var,
            values=["System", "Light", "Dark"], state="readonly", width=10,
        ).pack(side="left")
        ttk.Label(theme_row, text="(applies the next time you open Raonix)", style="Sub.TLabel").pack(side="left", padx=(6, 0))

        prompt_box = ttk.LabelFrame(outer, text="Extra instructions for Raonix", padding=10)
        prompt_box.pack(fill="both", expand=True)
        prompt_box.columnconfigure(0, weight=1)
        prompt_box.rowconfigure(1, weight=1)
        ttk.Label(prompt_box, text="System prompt (optional)").grid(row=0, column=0, sticky="w")
        self.system_text = tk.Text(
            prompt_box, height=5, wrap="word", font=(app.ui_font, 10),
            relief="flat", borderwidth=1, highlightthickness=1,
            highlightbackground="#d1d5db", highlightcolor="#2563eb",
        )
        self.system_text.grid(row=1, column=0, sticky="nsew", pady=(3, 8))
        self.system_text.insert("1.0", cfg.system_prompt)

        options = ttk.Frame(prompt_box)
        options.grid(row=2, column=0, sticky="w")
        ttk.Label(
            prompt_box,
            text="Temperature, top-p, top-k and presence are chosen automatically "
                 "from the model card. Mode in the main window adjusts presence for you.",
            style="Sub.TLabel",
        ).grid(row=3, column=0, sticky="w", pady=(8, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=self._close).pack(side="right")
        ttk.Button(buttons, text="Save", command=self._save, style="Accent.TButton").pack(
            side="right", padx=6
        )
        self.bind("<Escape>", lambda _e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _browse_model(self) -> None:
        path = filedialog.askopenfilename(
            parent=self, title="Choose a Raon-1 mini GGUF",
            filetypes=[("GGUF model", "*.gguf"), ("All files", "*")],
        )
        if path:
            self.model_var.set(path)

    def _browse_server(self) -> None:
        path = filedialog.askopenfilename(
            parent=self, title="Choose llama-server",
            filetypes=[("Executable", "*"), ("All files", "*")],
        )
        if path:
            self.server_var.set(path)

    def _build_server(self) -> None:
        self.app.build_server()

    def _int_field(self, var, label: str, lo: int, hi: int):
        try:
            value = int(var.get())
        except (tk.TclError, ValueError):
            messagebox.showerror("Check this setting", f"{label} must be a whole number.", parent=self)
            return None
        if not lo <= value <= hi:
            messagebox.showerror("Check this setting", f"{label} must be between {lo} and {hi}.", parent=self)
            return None
        return value

    def _save(self) -> None:
        port = self._int_field(self.port_var, "Port", 1, 65535)
        ctx = self._int_field(self.ctx_var, "Context size", 4096, 262144)
        threads = self._int_field(self.threads_var, "Threads", 1, 128)
        gpu = self._int_field(self.gpu_var, "GPU layers", 0, 999)
        max_tokens = self._int_field(self.max_tokens_var, "Max answer tokens", 128, 262144)
        if None in (port, ctx, threads, gpu, max_tokens):
            return
        if max_tokens > ctx:
            messagebox.showerror(
                "Check this setting",
                "Max answer tokens can't be larger than the context size. "
                "Raise the context size or lower Max answer tokens.",
                parent=self,
            )
            return
        theme_by_label = {"System": "system", "Light": "light", "Dark": "dark"}
        self.app.apply_settings({
            "model_path": self.model_var.get().strip(),
            "server_bin": self.server_var.get().strip(),
            "host": self.host_var.get().strip() or "127.0.0.1",
            "port": port,
            "ctx_size": ctx,
            "threads": threads,
            "gpu_layers": gpu,
            "max_tokens": max_tokens,
            "auto_start": bool(self.auto_var.get()),
            "agent_allow_shell": bool(self.shell_var.get()),
            "pet_enabled": bool(self.pet_var.get()),
            "theme": theme_by_label.get(self.theme_var.get(), "system"),
            "system_prompt": self.system_text.get("1.0", "end-1c").strip(),
        })
        self._close()

    def _close(self) -> None:
        self.app.settings_window = None
        self.destroy()


def main() -> None:
    apply_theme(getattr(load_config(), "theme", "system"))
    root = tk.Tk(className="Raonix")
    ChatApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()





