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
from collections import deque
from dataclasses import asdict, dataclass, fields
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from raonix_rtl import RTLInput, is_rtl, to_visual

APP_NAME = "Raonix"
APP_TITLE = "Raonix"
APP_VERSION = "1.0.1"
APP_TAGLINE = "Local AI workspace"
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
    "none": "None — fastest",
    "low": "Low",
    "medium": "Medium",
    "high": "High — default",
    "xhigh": "XHigh",
    "max": "Max — deepest",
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
        "on the user's computer. You were created by Mehrsam-6767 "
        "(GitHub: https://github.com/Mehrsam-6767). If asked who made you, say "
        "Mehrsam-6767 built Raonix; the underlying model is Raon-1 mini by "
        "KRAFTON AI, and Raonix is an independent project not affiliated with "
        "KRAFTON. Be warm, clear, and concise. Ask a short clarifying question "
        "only when it genuinely helps. Always answer in the language the user "
        "writes in."
    ),
    MODE_WORK: (
        "You are Raonix in Work mode, a focused local assistant for coding, analysis, "
        "writing, and planning. You were created by Mehrsam-6767 "
        "(GitHub: https://github.com/Mehrsam-6767). If asked who made you, say "
        "Mehrsam-6767 built Raonix; the underlying model is Raon-1 mini by "
        "KRAFTON AI, and Raonix is an independent project not affiliated with "
        "KRAFTON. Be precise, practical, and well structured. Prefer concrete "
        "steps, checklists, and code. Avoid unnecessary small talk. Always answer "
        "in the language the user writes in."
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

BG = "#f4f6fb"
CARD = "#ffffff"
BORDER = "#e2e8f0"
INK = "#0f172a"
MUTED = "#64748b"
ACCENT = "#0f766e"
ACCENT_HOVER = "#115e59"

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"
MODELS_DIR = APP_DIR / "models"
RUNTIME_DIR = APP_DIR / "runtime"

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "raonix"
LEGACY_CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "raon-chat"
CONFIG_PATH = CONFIG_DIR / "config.json"
LEGACY_CONFIG_PATH = LEGACY_CONFIG_DIR / "config.json"
MEMORY_PATH = CONFIG_DIR / "memory.json"
DEFAULT_MODEL_DIR = MODELS_DIR
SERVER_CANDIDATES = (
    RUNTIME_DIR / "bin" / "llama-server",
    RUNTIME_DIR / "llama.cpp" / "build" / "bin" / "llama-server",
    Path.home() / "llama.cpp-raon-mini" / "build" / "bin" / "llama-server",
    Path.home() / "llama.cpp" / "build" / "bin" / "llama-server",
    Path("/usr/local/bin/llama-server"),
)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


@dataclass
class AppConfig:
    model_path: str = ""
    server_bin: str = ""
    host: str = "127.0.0.1"
    port: int = 8099
    ctx_size: int = 24000
    threads: int = 8
    gpu_layers: int = 0
    auto_start: bool = True
    system_prompt: str = ""
    mode: str = "chat"
    reasoning_effort: str = "high"
    temperature: float = 1.0
    top_p: float = 0.95
    top_k: int = 20
    max_tokens: int = 4096
    presence_penalty: float = 1.5
    frequency_penalty: float = 0.0
    repeat_penalty: float = 1.0
    show_reasoning: bool = True
    keep_reasoning_history: bool = False
    auto_memory: bool = True
    reasoning_budget: int = -1
    extra_server_args: str = ""
    window_geometry: str = "1150x820"


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def human_bytes(num: float) -> str:
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(num) < 1024.0:
            return f"{num:.1f} {unit}"
        num /= 1024.0
    return f"{num:.1f} PiB"


def available_ram() -> int | None:
    """Best-effort available RAM in bytes (Linux /proc, then sysconf)."""
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    try:
        pages = os.sysconf("SC_AVPHYS_PAGES")
        size = os.sysconf("SC_PAGE_SIZE")
        if pages > 0 and size > 0:
            return pages * size
    except (ValueError, OSError, AttributeError):
        pass
    return None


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
    found = shutil.which("llama-server")
    return Path(found) if found else None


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


def save_config(cfg: AppConfig) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    except OSError:
        pass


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

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "entries": self.entries}
            self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass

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


class ChatApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.config = load_config()
        self.q: queue.Queue = queue.Queue()
        self.memory = MemoryStore()
        self.histories: dict[str, list[dict]] = {MODE_CHAT: [], MODE_WORK: []}
        self.history: list[dict] = self.histories[self.config.mode]
        self._session_new_memories: list[str] = []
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
        self.log_window: tk.Toplevel | None = None
        self.memory_window: tk.Toplevel | None = None
        self.log_text: tk.Text | None = None
        self.building = False
        self._build_proc: subprocess.Popen | None = None
        self._build_ui()
        self._refresh_paths()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(60, self._pump)
        self.root.after(450, self._autostart)

    # ---------------------------------------------------------------- UI ----

    def _build_ui(self) -> None:
        self.root.title(APP_TITLE)
        self.root.configure(bg=BG)
        geometry = self.config.window_geometry or "1150x820"
        match = re.match(r"(\d+)x(\d+)", str(geometry))
        if match:
            screen_w = self.root.winfo_screenwidth()
            screen_h = self.root.winfo_screenheight()
            width = min(int(match.group(1)), max(980, screen_w - 60))
            height = min(int(match.group(2)), max(640, screen_h - 90))
            geometry = f"{width}x{height}"
        self.root.geometry(geometry)
        self.root.minsize(900, 620)
        family = tkfont.nametofont("TkDefaultFont").actual("family")
        mono = tkfont.nametofont("TkFixedFont").actual("family")
        self.ui_font = family
        self.mono_font = mono
        self._load_icons()

        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", background=BG, foreground=INK, font=(family, 10))
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=INK)
        style.configure("Card.TLabel", background=CARD, foreground=INK)
        style.configure("Sub.TLabel", background=BG, font=(family, 9), foreground=MUTED)
        style.configure("Tiny.TLabel", background=BG, font=(family, 8), foreground="#94a3b8")
        style.configure("CardTiny.TLabel", background=CARD, font=(family, 8), foreground="#94a3b8")
        style.configure("Field.TLabel", background=CARD, font=(family, 9, "bold"), foreground="#334155")
        style.configure("Title.TLabel", background=BG, font=(family, 20, "bold"), foreground=INK)
        style.configure("Soft.TButton", padding=(11, 6))
        style.configure("TButton", padding=(9, 5))
        style.configure("TCheckbutton", background=CARD, foreground=INK)
        style.map("TCheckbutton", background=[("active", CARD)])
        style.configure("TCombobox", padding=4)
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                        font=(family, 10, "bold"), padding=(16, 8))
        style.map("Accent.TButton",
                  background=[("active", ACCENT_HOVER), ("!disabled", ACCENT)],
                  foreground=[("!disabled", "#ffffff")])


        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="New chat", accelerator="Ctrl+N", command=self.new_chat)
        file_menu.add_command(label="Export chat…", command=self.export_chat)
        file_menu.add_command(label="Memory & privacy…", command=self.show_memory)
        file_menu.add_separator()
        file_menu.add_command(label="Quit", command=self.on_close)
        menubar.add_cascade(label="File", menu=file_menu)
        server_menu = tk.Menu(menubar, tearoff=0)
        server_menu.add_command(label="Start / stop server", command=self.toggle_server)
        server_menu.add_command(label="Restart server", command=self.restart_server)
        server_menu.add_command(label="Server log", command=self.show_log)
        menubar.add_cascade(label="Server", menu=server_menu)
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Setup & help", command=self.show_help)
        help_menu.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.root.config(menu=menubar)
        self.root.bind("<Control-n>", lambda _e: self.new_chat())

        header = ttk.Frame(self.root, padding=(20, 14, 20, 8))
        header.pack(fill="x")
        left = ttk.Frame(header)
        left.pack(side="left", fill="x", expand=True)
        if self.mark_image is not None:
            tk.Label(left, image=self.mark_image, bg=BG).pack(side="left", padx=(0, 12))
        info = ttk.Frame(left)
        info.pack(side="left", fill="x", expand=True)
        title_row = ttk.Frame(info)
        title_row.pack(anchor="w")
        ttk.Label(title_row, text="Raonix", style="Title.TLabel").pack(side="left")
        ttk.Label(title_row, text="Private · Local", style="Sub.TLabel").pack(
            side="left", padx=(8, 0), pady=(10, 0)
        )
        self.model_var = tk.StringVar(value="")
        ttk.Label(info, textvariable=self.model_var, style="Sub.TLabel").pack(
            anchor="w", pady=(0, 2)
        )
        status_row = ttk.Frame(info)
        status_row.pack(anchor="w")
        self.dot = tk.Label(status_row, text="●", bg=BG, fg="#9ca3af", font=(family, 10))
        self.dot.pack(side="left")
        self.server_state_var = tk.StringVar(value="Stopped")
        ttk.Label(status_row, textvariable=self.server_state_var, font=(family, 9, "bold")).pack(
            side="left", padx=(4, 0)
        )
        self.server_detail_var = tk.StringVar(value="")
        ttk.Label(status_row, textvariable=self.server_detail_var, style="Sub.TLabel").pack(
            side="left", padx=(8, 0)
        )

        right = ttk.Frame(header)
        right.pack(side="right")
        self.start_btn = ttk.Button(
            right, text="Start server", command=self.toggle_server, style="Soft.TButton"
        )
        self.start_btn.pack(side="left", padx=4)
        self.memory_btn = ttk.Button(
            right, text="Memory · 0", command=self.show_memory, style="Soft.TButton"
        )
        self.memory_btn.pack(side="left", padx=4)
        ttk.Button(
            right, text="Settings", command=self.open_settings, style="Soft.TButton"
        ).pack(side="left", padx=4)
        ttk.Button(right, text="Help", command=self.show_help, style="Soft.TButton").pack(
            side="left", padx=4
        )

        self.banner = tk.Frame(self.root, bg="#fef3c7")
        self.banner_label = tk.Label(
            self.banner, text="", bg="#fef3c7", fg="#92400e", anchor="w",
            justify="left", wraplength=980, font=(family, 9),
        )
        self.banner_label.pack(side="left", fill="x", expand=True, padx=(12, 6), pady=6)
        tk.Button(
            self.banner, text="×", command=self._hide_banner, bg="#fef3c7",
            fg="#92400e", relief="flat", bd=0, font=(family, 11),
        ).pack(side="right", padx=8)

        self.controls = ttk.Frame(self.root, style="Card.TFrame")
        self.controls.pack(fill="x", padx=20, pady=(2, 8))
        inner = ttk.Frame(self.controls, style="Card.TFrame", padding=(14, 10))
        inner.pack(fill="x")

        selectors = ttk.Frame(inner, style="Card.TFrame")
        selectors.pack(side="left")
        ttk.Label(selectors, text="Reasoning", style="Field.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(selectors, text="Mode", style="Field.TLabel").grid(
            row=0, column=1, sticky="w", padx=(16, 0)
        )
        self.effort_var = tk.StringVar(
            value=REASONING_LABELS.get(self.config.reasoning_effort, "High — default")
        )
        self.effort_combo = ttk.Combobox(
            selectors, textvariable=self.effort_var,
            values=[REASONING_LABELS[key] for key in REASONING_LEVELS],
            state="readonly", width=16,
        )
        self.effort_combo.grid(row=1, column=0, sticky="w", pady=(2, 0))
        self.effort_var.trace_add("write", lambda *_: self._on_gen_setting())
        self.mode_frame = tk.Frame(selectors, bg="#e2e8f0")
        self.mode_frame.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=(2, 0))
        self.mode_buttons: dict[str, tk.Button] = {}
        for key in MODES:
            button = tk.Button(
                self.mode_frame, text=MODE_LABELS[key],
                command=lambda k=key: self.set_mode(k),
                relief="flat", bd=0, padx=18, pady=4, cursor="hand2",
                font=(family, 9, "bold"), highlightthickness=0,
            )
            button.pack(side="left", padx=2, pady=2)
            self.mode_buttons[key] = button
        self._update_mode_buttons()

        hint = ttk.Frame(inner, style="Card.TFrame")
        hint.pack(side="left", padx=(22, 0), pady=(16, 0))
        self.mode_hint_var = tk.StringVar(
            value=MODE_TAGLINES.get(self.config.mode, MODE_TAGLINES[MODE_CHAT])
        )
        ttk.Label(
            hint, textvariable=self.mode_hint_var, style="CardTiny.TLabel"
        ).pack(anchor="w")
        ttk.Label(
            hint, text="Sampling is tuned automatically for Raon-1 mini.",
            style="CardTiny.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        actions = ttk.Frame(inner, style="Card.TFrame")
        actions.pack(side="right")
        self.show_reasoning_var = tk.BooleanVar(value=self.config.show_reasoning)
        self.show_reasoning_check = ttk.Checkbutton(
            actions, text="Show thinking", variable=self.show_reasoning_var,
            command=self._on_toggle_reasoning,
        )
        self.show_reasoning_check.pack(side="left", padx=(0, 10))
        ttk.Button(
            actions, text="New chat", command=self.new_chat, style="Soft.TButton"
        ).pack(side="left")

        body = tk.Frame(self.root, bg=BG)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        chat_card = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        chat_card.grid(row=0, column=0, sticky="nsew")
        chat_card.rowconfigure(0, weight=1)
        chat_card.columnconfigure(0, weight=1)
        self.chat = tk.Text(
            chat_card, wrap="word", state="disabled", padx=22, pady=18,
            relief="flat", borderwidth=0, highlightthickness=0,
            bg=CARD, fg=INK, font=(family, 11), spacing1=2, spacing3=3,
            selectbackground="#bfdbfe",
        )
        self.chat.grid(row=0, column=0, sticky="nsew")
        chat_scroll = ttk.Scrollbar(chat_card, orient="vertical", command=self.chat.yview)
        chat_scroll.grid(row=0, column=1, sticky="ns")
        self.chat.configure(yscrollcommand=chat_scroll.set)

        self.chat.tag_configure("welcome_title", foreground=INK, font=(family, 19, "bold"), spacing1=16, spacing3=6)
        self.chat.tag_configure("welcome_sub", foreground=ACCENT, font=(family, 10, "bold"), spacing1=12, spacing3=2)
        self.chat.tag_configure("welcome", foreground=MUTED, font=(family, 10), spacing3=2, lmargin1=4, lmargin2=4)
        self.chat.tag_configure("user_name", foreground="#2563eb", font=(family, 10, "bold"), spacing1=12)
        self.chat.tag_configure("user", foreground=INK, font=(family, 11), spacing3=6, lmargin1=4, lmargin2=4)
        self.chat.tag_configure("assistant_name", foreground=ACCENT, font=(family, 10, "bold"), spacing1=12)
        self.chat.tag_configure("assistant", foreground=INK, font=(family, 11), spacing3=4, lmargin1=4, lmargin2=4)
        self.chat.tag_configure("reasoning_label", foreground=MUTED, font=(family, 9, "italic"), spacing1=6)
        self.chat.tag_configure("reasoning", foreground=MUTED, font=(family, 10, "italic"), lmargin1=20, lmargin2=20, spacing3=4)
        self.chat.tag_configure("meta", foreground="#94a3b8", font=(family, 9), spacing3=10)
        self.chat.tag_configure("error", foreground="#b91c1c", font=(family, 10, "bold"), spacing1=6, spacing3=6)
        self.chat.tag_configure("code", font=(mono, 10), background="#f1f5f9", lmargin1=10, lmargin2=10)
        self.chat.tag_configure("rtl", justify="right", rmargin=10)

        self.chat_menu = tk.Menu(self.chat, tearoff=0)
        self.chat_menu.add_command(label="Copy", command=self._copy_chat_selection)
        self.chat_menu.add_command(label="Select all", command=lambda: self.chat.tag_add("sel", "1.0", "end"))
        self.chat_menu.add_separator()
        self.chat_menu.add_command(label="Remember selection", command=self._remember_selection)
        self.chat.bind("<Button-3>", self._show_chat_menu)
        self.chat.bind("<Control-c>", self._copy_chat_selection)

        self.examples_bar = tk.Frame(self.root, bg=BG)
        self._build_examples()

        self.input_frame = tk.Frame(self.root, bg=BG)
        self.input_frame.columnconfigure(0, weight=1)
        input_card = tk.Frame(
            self.input_frame, bg=CARD, highlightbackground=BORDER, highlightthickness=1
        )
        input_card.grid(row=0, column=0, sticky="nsew")
        input_card.columnconfigure(0, weight=1)
        self.input = tk.Text(
            input_card, height=4, wrap="word", font=(family, 11), undo=True,
            relief="flat", borderwidth=0, highlightthickness=0,
            bg=CARD, fg=INK, insertbackground=INK, padx=14, pady=10,
        )
        self.input.grid(row=0, column=0, sticky="nsew")
        self.input_editor = RTLInput(self.input, self.send)
        buttons = tk.Frame(self.input_frame, bg=BG)
        buttons.grid(row=0, column=1, sticky="ns", padx=(8, 0))
        self.send_btn = ttk.Button(buttons, text="Send", command=self.send, style="Accent.TButton")
        self.send_btn.pack(fill="x", pady=(0, 5))
        self.stop_btn = ttk.Button(
            buttons, text="Stop", command=self.stop_generation,
            state="disabled", style="Soft.TButton",
        )
        self.stop_btn.pack(fill="x")
        tk.Label(
            self.input_frame, text="Enter to send  ·  Shift+Enter for a new line",
            bg=BG, fg="#94a3b8", font=(family, 8),
        ).grid(row=1, column=0, sticky="w", padx=2, pady=(4, 0))

        statusbar = tk.Frame(self.root, bg=BG)
        statusbar.pack(side="bottom", fill="x", padx=20, pady=(2, 10))
        self.status_var = tk.StringVar(value="Starting…")
        tk.Label(
            statusbar, textvariable=self.status_var, bg=BG, fg=MUTED, font=(family, 8)
        ).pack(side="left")
        self.stats_var = tk.StringVar(value="")
        tk.Label(
            statusbar, textvariable=self.stats_var, bg=BG, fg="#94a3b8", font=(family, 8)
        ).pack(side="right")

        self.input_frame.pack(side="bottom", fill="x", padx=20, pady=(6, 4))
        self._update_examples()
        body.pack(side="top", fill="both", expand=True, padx=20, pady=(0, 2))
        self.input.focus_set()
        self._render_all()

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
            self.examples_bar, text="Try:", bg=BG, fg=MUTED, font=(self.ui_font, 9)
        ).pack(side="left", padx=(2, 6))
        for example_label, example_prompt in EXAMPLES.get(self.config.mode, EXAMPLES[MODE_CHAT]):
            self._chip(example_label, example_prompt)

    def _chip(self, text: str, prompt: str) -> None:
        button = tk.Button(
            self.examples_bar, text=text, command=lambda: self._use_example(prompt),
            bg="#e8eef7", fg="#334155", activebackground="#dbe6f5",
            activeforeground=INK, relief="flat", bd=0, padx=12, pady=5,
            cursor="hand2", font=(self.ui_font, 9),
        )
        button.pack(side="left", padx=(0, 6))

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
        else:
            bar.pack(side="bottom", fill="x", padx=20, pady=(6, 0), after=input_frame)

    def _update_mode_buttons(self) -> None:
        if not hasattr(self, "mode_buttons"):
            return
        for key, button in self.mode_buttons.items():
            active = key == self.config.mode
            button.configure(
                bg=ACCENT if active else "#eef2f7",
                fg="#ffffff" if active else "#334155",
                activebackground=ACCENT_HOVER if active else "#dbe6f5",
                activeforeground="#ffffff" if active else INK,
                state="disabled" if self.generating else "normal",
            )

    def set_mode(self, mode: str) -> None:
        if mode not in MODE_LABELS or mode == self.config.mode:
            return
        if self.generating:
            self.root.bell()
            return
        self.config.mode = mode
        save_config(self.config)
        self._apply_sampling()
        self.history = self.histories[mode]
        self._update_mode_buttons()
        self.mode_hint_var.set(MODE_TAGLINES.get(mode, ""))
        self._build_examples()
        self._render_all()
        self._update_examples()
        self.stats_var.set("")
        self.status_var.set(f"{MODE_LABELS[mode]} mode. {MODE_TAGLINES[mode]}")
        self.input.focus_set()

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

    def _show_chat_menu(self, event) -> None:
        try:
            self.chat_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.chat_menu.grab_release()

    # ---------------------------------------------------------- rendering ---

    @staticmethod
    def _blank_stream() -> dict:
        return {"reasoning": "", "content": "", "reasoning_header": False, "content_started": False}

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

    def _render_all(self) -> None:
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")
        if not self.history:
            self._show_welcome()
            return
        for message in self.history:
            if message["role"] == "user":
                rtl = is_rtl(message["content"])
                self._append("You\n", "user_name", rtl=rtl)
                self._append(message["content"] + "\n", "user")
            else:
                rtl = is_rtl(message.get("content", "")) or is_rtl(message.get("reasoning", ""))
                self._append("Raonix\n", "assistant_name", rtl=rtl)
                if self.config.show_reasoning and message.get("reasoning"):
                    self._append("Thinking\n", "reasoning_label", rtl=rtl)
                    self._append(message["reasoning"] + "\n", "reasoning")
                self._append(message["content"] + "\n", "assistant")
                if message.get("meta"):
                    self._append(message["meta"] + "\n", "meta", rtl=rtl)
        self.chat.see("end")

    def _show_welcome(self) -> None:
        mode = self.config.mode
        mode_title = "Chat mode" if mode == MODE_CHAT else "Work mode"
        self._append("Welcome to Raonix\n", "welcome_title")
        self._append(
            f"{mode_title} — {MODE_TAGLINES.get(mode, '')}\n",
            "welcome",
        )
        self._append(
            "A private assistant powered by Raon-1 mini, running entirely on this computer.\n",
            "welcome",
        )
        self._append("Tips\n", "welcome_sub")
        self._append("• Raonix remembers details you mention, shared across Chat and Work.\n", "welcome")
        self._append("• Higher reasoning means more thinking before the answer.\n", "welcome")
        self._append("• Your conversations stay on this machine.\n", "welcome")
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
            max_tokens = int(self.config.max_tokens)
        except (TypeError, ValueError):
            ctx, max_tokens = 24000, 4096
        self.config.max_tokens = max(128, min(max_tokens, max(256, ctx - 512)))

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
        self._update_ram_banner()
        self._update_memory_button()

    def _update_model_label(self) -> None:
        model = resolve_model(self.config.model_path)
        if model is None:
            self.model_var.set("no GGUF selected — open Settings")
            return
        try:
            size = human_bytes(model.stat().st_size)
        except OSError:
            size = ""
        self.model_var.set(f"{model.name}  ·  {size}")

    def _update_ram_banner(self) -> None:
        model = resolve_model(self.config.model_path)
        ram = available_ram()
        if model is None or ram is None:
            self.banner.pack_forget()
            return
        try:
            size = model.stat().st_size
        except OSError:
            self.banner.pack_forget()
            return
        if size <= ram * 1.02:
            self.banner.pack_forget()
            return
        self.banner_label.configure(
            text=(
                f"Large model: {human_bytes(size)} on {human_bytes(ram)} free memory. "
                "It still works, but replies may be slow. Close other apps for speed."
            )
        )
        self.banner.pack(fill="x", before=self.controls)

    def _hide_banner(self) -> None:
        self.banner.pack_forget()

    def _set_server_state(self, state: str, detail: str | None = None) -> None:
        colors = {"ready": "#16a34a", "loading": "#f59e0b", "error": "#dc2626", "stopped": "#9ca3af"}
        labels = {"ready": "Ready", "loading": "Loading…", "error": "Error", "stopped": "Stopped"}
        self.dot.configure(foreground=colors.get(state, "#9ca3af"))
        self.server_state_var.set(labels.get(state, state))
        if detail is not None:
            self.server_detail_var.set(detail[-120:])

    # ------------------------------------------------------- server life ----

    def _autostart(self) -> None:
        if self._shutdown or not self.config.auto_start:
            return
        if resolve_model(self.config.model_path) is None:
            self._set_server_state("error", "model not found")
            self.status_var.set("No GGUF found. Open Settings to choose the model file.")
            return
        if resolve_server(self.config.server_bin) is None:
            self._set_server_state("error", "server not found")
            self.status_var.set("llama-server not found. Open Settings to locate or build it.")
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
                messagebox.showerror(
                    "Model not found",
                    "No .gguf file was found.\n\n"
                    "Open Settings and choose the Raon-1 mini GGUF file or its folder.",
                )
            return
        if binary is None:
            self._set_server_state("error", "server not found")
            if user_initiated:
                messagebox.showerror(
                    "llama-server not found",
                    "This model needs llama-server from the KRAFTON fork "
                    "(raon-1-mini branch).\n\n"
                    "Open Settings -> Build server from source, or locate an existing "
                    "llama-server binary built from that fork.",
                )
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
                messagebox.showerror(
                    "Port busy",
                    f"Port {self.config.port} is in use and no nearby free port was found.",
                )
                return
            self.status_var.set(f"Port {self.config.port} is busy; using {new_port} instead.")
            self.config.port = new_port
            save_config(self.config)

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
                messagebox.showerror("Invalid extra server args", str(exc))
                return

        self.server_log.clear()
        self.last_server_error = None
        self._set_server_state("loading", "starting…")
        self.start_btn.configure(text="Stop server")
        self.status_var.set("Starting llama-server…")
        self._append_log("$ " + shlex.join(cmd))
        env = os.environ.copy()
        lib_path = str(binary.parent)
        if env.get("LD_LIBRARY_PATH"):
            env["LD_LIBRARY_PATH"] = lib_path + ":" + env["LD_LIBRARY_PATH"]
        else:
            env["LD_LIBRARY_PATH"] = lib_path
        try:
            self.server_proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, start_new_session=True,
                cwd=str(binary.parent), env=env,
            )
        except OSError as exc:
            self.server_proc = None
            self._set_server_state("error", "failed to launch")
            messagebox.showerror("Could not start server", str(exc))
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
        if self.server_ready or self.server_proc is not None:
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
        win.title("llama-server log")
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
        text.insert("end", "\n".join(self.server_log) + ("\n" if self.server_log else ""))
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
        elif kind == "server_ready":
            if not self._want_server:
                return
            owned = bool(msg[1])
            self.server_ready = True
            self.server_owned = owned
            detail = "local model" if owned else "existing server"
            self._set_server_state("ready", detail)
            self.start_btn.configure(text="Stop server")
            self.status_var.set("Ready. Type a message.")
            self.input.focus_set()
        elif kind == "server_exit":
            proc, code = msg[1], msg[2]
            if proc is not self.server_proc or self._stopping:
                return
            self._want_server = False
            self.server_proc = None
            self.server_ready = False
            self._set_server_state("error", f"exited ({code})")
            self.start_btn.configure(text="Start server")
            self.status_var.set("Server exited unexpectedly — see Server log.")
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
            self.status_var.set("Server failed to start.")
            detail = self.last_server_error or msg[1]
            hint = ""
            combined = f"{detail} {msg[1]}".lower()
            if "raon1" in combined or "unknown model architecture" in combined:
                hint = (
                    "\n\nThis llama-server build does not support the raon1 architecture. "
                    "Use the KRAFTON fork: Settings -> Build server from source."
                )
            messagebox.showerror("Server failed to start", detail + hint)
        elif kind == "status":
            if not self.generating:
                self.status_var.set(msg[1])
        elif kind == "delta":
            self._handle_delta(msg[1], msg[2])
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
            self.status_var.set("Server built successfully.")
            messagebox.showinfo(
                "Build complete",
                f"llama-server was built:\n{msg[1]}\n\nIt has been selected automatically.",
            )
        elif kind == "build_error":
            self.building = False
            self.status_var.set("Server build failed — see Server log.")
            messagebox.showerror("Build failed", msg[1])

    # --------------------------------------------------------------- chat ----

    def send(self) -> None:
        if self.generating:
            return
        text = self.input_editor.get().strip()
        if not text:
            return
        if not self.server_ready:
            messagebox.showwarning(
                "Server not ready",
                "The model server is not ready yet. Wait for the status dot to turn green, "
                "or start it with the button in the top-right corner.",
            )
            return
        self._read_gen_settings()
        if self.config.max_tokens >= self.config.ctx_size:
            messagebox.showwarning(
                "Max tokens too high",
                f"Max tokens ({self.config.max_tokens}) must be smaller than the "
                f"server context size ({self.config.ctx_size}). Lower Max tokens or "
                "raise the context size in Settings and restart the server.",
            )
            return
        self._session_new_memories = []
        if self.config.auto_memory:
            self._session_new_memories = self.memory.observe(text, self.config.mode)
            if self._session_new_memories:
                self._update_memory_button()
        self.input_editor.clear()
        self.history.append({"role": "user", "content": text})
        self._update_examples()
        self._append("You\n", "user_name", rtl=is_rtl(text))
        self._append(text + "\n", "user")
        self._begin_assistant()
        self.generating = True
        self.stop_requested.clear()
        self.send_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.show_reasoning_check.configure(state="disabled")
        self._set_mode_buttons_enabled(False)
        self.status_var.set(
            "Thinking…" if self.config.reasoning_effort != "none" else "Generating…"
        )
        payload = self._build_payload()
        threading.Thread(
            target=self._generate,
            args=(payload, self.config.host, int(self.config.port)),
            daemon=True,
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

    def _handle_chat_done(self, stats: dict, stopped: bool) -> None:
        if not self.generating:
            return
        content = self._stream.get("content", "")
        reasoning = self._stream.get("reasoning", "")
        self._stream_dirty = False
        self._redraw_stream()
        if not content.strip() and not reasoning.strip():
            self._append("(no output)\n", "error")
        meta = self._format_stats(stats, stopped)
        if meta:
            self._append(meta + "\n", "meta", rtl=is_rtl(content) or is_rtl(reasoning))
        if content.strip() or reasoning.strip():
            self.history.append({
                "role": "assistant",
                "content": content,
                "reasoning": reasoning,
                "meta": meta,
            })
        else:
            self._render_all()
        self.generating = False
        self.send_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.show_reasoning_check.configure(state="normal")
        self._set_mode_buttons_enabled(True)
        self._update_mode_buttons()
        if self._session_new_memories:
            self.status_var.set("Ready · memory updated.")
            self._session_new_memories = []
        else:
            self.status_var.set("Stopped." if stopped else "Ready.")
        self.stats_var.set(meta)
        self.input.focus_set()
        if self._pending_new_chat:
            self._pending_new_chat = False
            self.root.after(10, self.new_chat)

    def _handle_chat_error(self, message: str) -> None:
        if not self.generating:
            return
        self.generating = False
        self._stream_dirty = False
        self.send_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.show_reasoning_check.configure(state="normal")
        self._set_mode_buttons_enabled(True)
        self._update_mode_buttons()
        self.status_var.set("Generation failed.")
        self.stats_var.set("")
        if self._pending_new_chat:
            self._pending_new_chat = False
            self.new_chat()
            return
        restore = ""
        if self.history and self.history[-1]["role"] == "user":
            restore = self.history.pop()["content"]
        self._render_all()
        self._update_examples()
        existing = self.input_editor.get()
        if not existing.strip() and restore:
            self.input_editor.set_text(restore)
        messagebox.showerror("Generation failed", message[:1600])

    @staticmethod
    def _format_stats(stats: dict, stopped: bool) -> str:
        parts: list[str] = []
        if stopped:
            parts.append("stopped")
        prompt_n = stats.get("prompt_n")
        predicted_n = stats.get("predicted_n")
        tok_s = stats.get("tok_s")
        total_s = stats.get("total_s")
        if prompt_n:
            parts.append(f"prompt {int(prompt_n)} tok")
        if predicted_n:
            parts.append(f"output {int(predicted_n)} tok")
        if tok_s:
            parts.append(f"{float(tok_s):.2f} tok/s")
        if total_s:
            parts.append(f"{float(total_s):.1f}s")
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
        self.history.clear()
        self._session_new_memories = []
        self._stream = self._blank_stream()
        self._render_all()
        self._update_examples()
        self.stats_var.set("")
        mode_label = MODE_LABELS.get(self.config.mode, "Chat")
        self.status_var.set(f"New {mode_label} conversation. Memory is kept.")
        self.input.focus_set()

    def export_chat(self) -> None:
        if not self.history:
            messagebox.showinfo("Nothing to export", "There is no conversation yet.")
            return
        path = filedialog.asksaveasfilename(
            title="Export chat",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("Text", "*.txt")],
            initialfile="raonix-chat.md",
        )
        if not path:
            return
        lines = [
            "# Raonix chat",
            "",
            f"- Exported: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"- Mode: `{MODE_LABELS.get(self.config.mode, 'Chat')}`",
            f"- Model: `{Path(self.config.model_path).name}`",
            f"- Reasoning effort: `{self.config.reasoning_effort}`",
            "",
        ]
        for message in self.history:
            if message["role"] == "user":
                lines.extend(["## You", "", message["content"], ""])
            else:
                lines.extend(["## Raonix", ""])
                if message.get("reasoning"):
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
            messagebox.showerror("Export failed", str(exc))
            return
        self.status_var.set(f"Exported to {path}")

    def on_close(self) -> None:
        if self.generating:
            if not messagebox.askyesno("Quit", "A response is still generating. Quit anyway?"):
                return
        self._shutdown = True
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
            self.config.window_geometry = self.root.geometry()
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
                "Restart server?",
                "Server settings changed. Restart llama-server now to apply them?",
            ):
                self.restart_server()
        elif old != new:
            self.status_var.set("Settings saved. Start the server when ready.")

    def build_server(self) -> None:
        if self.building:
            messagebox.showinfo("Build in progress", "The server is already being built.")
            return
        if self.server_proc is not None:
            messagebox.showwarning(
                "Server is running",
                "Stop the server before building it.",
            )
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
                "cmake", "-B", str(destination / "build"),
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
            text=True, bufsize=1,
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
            relief="flat", bg="#ffffff", fg="#111827",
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
        ttk.Button(buttons, text="Server log", command=self.show_log).pack(side="right", padx=6)
        ttk.Button(buttons, text="Build server", command=self.build_server).pack(side="right")

    def _help_text(self) -> str:
        model = resolve_model(self.config.model_path)
        model_name = model.name if model else "(none selected)"
        return f"""Raonix — local AI workspace

MODES
  Chat   conversation, ideas and everyday questions.
  Work   code, analysis, writing and planning.
  Both modes share one persistent memory (Memory button). Facts you mention are
  saved locally and used again in later sessions, across both modes.

MODEL
  {model_name}
  Architecture: raon1 (28.8B total / 4.3B active MoE, hybrid RDA + gated MLA)
  Context: up to 262,144 tokens (this app defaults to {self.config.ctx_size})

WHY A SPECIAL SERVER?
  Raon-1 mini is a custom architecture. Upstream llama.cpp releases, Ollama and
  LM Studio cannot load it. It needs llama-server built from KRAFTON's fork:
      https://github.com/krafton-ai/llama.cpp  (branch: raon-1-mini)

BUILD COMMANDS (the Settings button can do this for you)
      git clone --branch raon-1-mini --depth 1 https://github.com/krafton-ai/llama.cpp
      cd llama.cpp
      cmake -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF
      cmake --build build -j --target llama-server
  Then point Settings -> Server binary at build/bin/llama-server.

REASONING EFFORT
  The model has six levels, sent per request:
      none    thinking disabled
      low     thinks least
      medium
      high    model default
      xhigh
      max     thinks longest
  Raon implements this with activation steering at specific layers, not just a
  prompt hint. Changing the level clears the server's prompt cache for that slot.
  Reasoning is shown in grey under "Thinking"; toggle it with "Show thinking".

RECOMMENDED SAMPLING (from the model card)
  temperature 1.0, top_p 0.95, top_k 20, repetition 1.0
  presence_penalty 1.5 for chat / general use, 0 for coding and math.
  The app sets these automatically. Just pick a Mode in the main window:
      Chat   -> presence 1.5
      Work   -> presence 0
  Give reasoning room: Max answer tokens is a cap that includes the thinking
  tokens (Settings -> Max answer tokens).

MEMORY & PRIVACY
  Memory lives in ~/.config/raonix/memory.json and is used only by this app.
  Nothing is uploaded. Use the Memory button to review, add or forget entries.
  Turn automatic learning off if you prefer to save facts manually (right-click
  a message -> Remember selection). New chat keeps memory but clears the visible
  conversation for the current mode.

LANGUAGES
  Persian and Arabic text is shaped and right-aligned in the chat and input.
  The model still receives logical Unicode, so copy, memory and prompts stay
  correct. Mixed English/Persian messages work too.

HARDWARE NOTE
  This GGUF is large. If it does not fit in RAM, llama.cpp memory-maps it and
  reads missing pages from disk: it still works, but generation can be very slow.
  Lower the context size, close other apps, or use a smaller quant (e.g. Q2/IQ2)
  if you need speed. GPU offload is available via Settings -> GPU layers when the
  server is built with a GPU backend.

TROUBLESHOOTING
  "unknown model architecture: raon1"
      You are running an upstream llama.cpp build. Build the KRAFTON fork.
  "failed to allocate" / out of memory
      Lower the context size in Settings and restart.
  Server takes a long time to become ready
      Loading a 16 GB GGUF from disk on CPU is slow. Watch Server log.
  Empty answer / finish_reason length
      Raise Max answer tokens in Settings (thinking counts toward it) or lower
      reasoning effort.
  Garbled or repeated output
      Use the recommended sampling values above.

CREDITS
  Raonix {APP_VERSION} — {COPYRIGHT}
  Licensed under the MIT License.
  {DISCLAIMER}
  Model:  https://huggingface.co/KRAFTON/Raon-1-mini-gguf
  Fork:   https://github.com/krafton-ai/llama.cpp/tree/raon-1-mini
  Docs:   https://raon.krafton.ai/en/docs/reasoning
"""

    def show_about(self) -> None:
        messagebox.showinfo(
            f"About {APP_NAME}",
            f"{APP_NAME} {APP_VERSION}\n"
            f"{APP_TAGLINE}\n\n"
            f"{COPYRIGHT}\n"
            "Licensed under the MIT License.\n\n"
            f"{DISCLAIMER}\n\n"
            "Raon-1 mini is used under its own licence (Apache 2.0).\n"
            "Runs entirely on this computer.",
        )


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
        self.entry_editor = RTLInput(self.entry, self._add)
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
                f"Stored at {MEMORY_PATH} · never uploaded. "
                "Right-click any message and choose “Remember selection” to save a fact."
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
        self.listbox.delete(0, "end")
        for entry in self.app.memory.entries:
            mode = "Work" if entry.get("mode") == MODE_WORK else "Chat"
            source = "auto" if entry.get("source") == "auto" else "saved"
            display = to_visual(entry["text"])[0]
            self.listbox.insert(
                "end", f"[{mode} · {source}]  {display}"
            )
        if not self.app.memory.entries:
            self.listbox.insert("end", "  Nothing yet — mention something about yourself.")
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
            messagebox.showinfo(
                "Already there",
                "Memory entries need at least a few words and are not duplicated.",
                parent=self,
            )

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
        self.geometry("800x680")
        self.minsize(700, 600)
        self.transient(app.root)
        cfg = app.config

        self.model_var = tk.StringVar(value=cfg.model_path)
        self.server_var = tk.StringVar(value=cfg.server_bin)
        self.host_var = tk.StringVar(value=cfg.host)
        self.port_var = tk.IntVar(value=int(cfg.port))
        self.ctx_var = tk.IntVar(value=int(cfg.ctx_size))
        self.threads_var = tk.IntVar(value=int(cfg.threads))
        self.gpu_var = tk.IntVar(value=int(cfg.gpu_layers))
        self.auto_var = tk.BooleanVar(value=bool(cfg.auto_start))
        self.keep_var = tk.BooleanVar(value=bool(cfg.keep_reasoning_history))
        self.budget_var = tk.IntVar(value=int(cfg.reasoning_budget))
        self.max_var = tk.IntVar(value=int(cfg.max_tokens))
        self.extra_var = tk.StringVar(value=cfg.extra_server_args)

        outer = ttk.Frame(self, padding=12)
        outer.pack(fill="both", expand=True)

        server_box = ttk.LabelFrame(outer, text="Model & server", padding=10)
        server_box.pack(fill="x", pady=(0, 10))
        server_box.columnconfigure(1, weight=1)

        ttk.Label(server_box, text="GGUF model").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(server_box, textvariable=self.model_var).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(server_box, text="Browse…", command=self._browse_model).grid(row=0, column=2)

        ttk.Label(server_box, text="llama-server").grid(row=1, column=0, sticky="w", pady=3)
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

        perf = ttk.Frame(server_box)
        perf.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(perf, text="Context").pack(side="left")
        ttk.Spinbox(
            perf, textvariable=self.ctx_var, from_=512, to=262144, increment=1024, width=8
        ).pack(side="left", padx=(4, 14))
        ttk.Label(perf, text="Threads").pack(side="left")
        ttk.Spinbox(perf, textvariable=self.threads_var, from_=1, to=256, width=5).pack(
            side="left", padx=(4, 14)
        )
        ttk.Label(perf, text="GPU layers").pack(side="left")
        ttk.Spinbox(perf, textvariable=self.gpu_var, from_=0, to=999, width=5).pack(
            side="left", padx=(4, 0)
        )
        ttk.Checkbutton(
            server_box, text="Start the server automatically when the app opens",
            variable=self.auto_var,
        ).grid(row=4, column=0, columnspan=3, sticky="w", pady=(8, 0))

        prompt_box = ttk.LabelFrame(outer, text="Prompt & reasoning", padding=10)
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
        ttk.Checkbutton(
            options, text="Keep previous thinking in chat history (more tokens)",
            variable=self.keep_var,
        ).pack(anchor="w")
        budget = ttk.Frame(prompt_box)
        budget.grid(row=3, column=0, sticky="w", pady=(6, 0))
        ttk.Label(budget, text="Thinking budget (tokens, -1 = unlimited)").pack(side="left")
        ttk.Spinbox(
            budget, textvariable=self.budget_var, from_=-1, to=131072,
            increment=256, width=9,
        ).pack(side="left", padx=(6, 16))
        ttk.Label(budget, text="Max answer tokens").pack(side="left")
        ttk.Spinbox(
            budget, textvariable=self.max_var, from_=128, to=131072,
            increment=256, width=9,
        ).pack(side="left", padx=(6, 0))
        ttk.Label(
            prompt_box,
            text="Temperature, top-p, top-k and presence are chosen automatically "
                 "from the model card. Mode in the main window adjusts presence for you.",
            style="Sub.TLabel",
        ).grid(row=4, column=0, sticky="w", pady=(8, 0))

        extra = ttk.Frame(outer)
        extra.pack(fill="x", pady=(8, 0))
        extra.columnconfigure(1, weight=1)
        ttk.Label(extra, text="Extra server args").grid(row=0, column=0, sticky="w")
        ttk.Entry(extra, textvariable=self.extra_var).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Label(
            outer,
            text="Changing model, host, port, context, threads, GPU layers or extra args "
                 "requires a server restart.",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(8, 0))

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

    def _save(self) -> None:
        try:
            port = int(self.port_var.get())
            ctx = int(self.ctx_var.get())
            threads = int(self.threads_var.get())
            gpu = int(self.gpu_var.get())
            budget = int(self.budget_var.get())
            max_tokens = int(self.max_var.get())
        except (tk.TclError, ValueError):
            messagebox.showerror("Invalid settings", "Port, context, threads, GPU layers, "
                                 "thinking budget and max tokens must be whole numbers.",
                                 parent=self)
            return
        if not 1 <= port <= 65535:
            messagebox.showerror("Invalid port", "Port must be between 1 and 65535.", parent=self)
            return
        if ctx < 512:
            messagebox.showerror("Invalid context", "Context must be at least 512 tokens.", parent=self)
            return
        if threads < 1 or gpu < 0 or budget < -1 or max_tokens < 128:
            messagebox.showerror("Invalid settings", "Threads must be >= 1, GPU layers >= 0, "
                                 "thinking budget >= -1 and max tokens >= 128.", parent=self)
            return
        if max_tokens >= ctx:
            messagebox.showerror(
                "Invalid max tokens",
                "Max answer tokens must be smaller than the context size.",
                parent=self,
            )
            return
        self.app.apply_settings({
            "model_path": self.model_var.get().strip(),
            "server_bin": self.server_var.get().strip(),
            "host": self.host_var.get().strip() or "127.0.0.1",
            "port": port,
            "ctx_size": ctx,
            "threads": threads,
            "gpu_layers": gpu,
            "auto_start": bool(self.auto_var.get()),
            "system_prompt": self.system_text.get("1.0", "end-1c").strip(),
            "keep_reasoning_history": bool(self.keep_var.get()),
            "reasoning_budget": budget,
            "max_tokens": max_tokens,
            "extra_server_args": self.extra_var.get().strip(),
        })
        self._close()

    def _close(self) -> None:
        self.app.settings_window = None
        self.destroy()


def main() -> None:
    root = tk.Tk(className="Raonix")
    ChatApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()





