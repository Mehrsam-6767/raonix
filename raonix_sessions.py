# -*- coding: utf-8 -*-
"""Persistent conversation sessions for Raonix.

Each session is a small JSON file under ``~/.config/raonix/sessions``. The
store is intentionally dependency-free so it works with the stdlib-only app.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

def _config_root() -> Path:
    if sys.platform.startswith("win"):
        root = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        return root / "Raonix"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Raonix"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "raonix"


SESSIONS_DIR = _config_root() / "sessions"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def fallback_title(text: str) -> str:
    """A readable title from the first user message."""
    text = " ".join((text or "").split())
    text = text.strip("\"'`“”‘’ ")
    text = re.sub(r"^(please|hey|hi|hello|سلام|لطفاً)\s+", "", text, flags=re.I)
    if len(text) > 64:
        text = text[:64].rsplit(" ", 1)[0]
    return text.rstrip(" .,:;!?؟") or "New chat"


def clean_title(raw: str) -> str:
    """Normalise a title returned by the model."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    raw = raw.splitlines()[0].strip()
    raw = re.sub(
        r"^(?:title|conversation title|chat title)\s*[:：\-]\s*",
        "",
        raw,
        flags=re.I,
    )
    raw = raw.strip("\"'`“”‘’ ")
    raw = raw.strip(" .,:;!?؟\"'`“”‘’")
    if len(raw) > 64:
        raw = raw[:64].rsplit(" ", 1)[0]
    return raw.strip()


@dataclass
class Session:
    id: str
    title: str
    mode: str
    created: str
    updated: str
    messages: list[dict] = field(default_factory=list)
    title_generated: bool = False

    @property
    def is_empty(self) -> bool:
        return not any(
            m.get("role") in ("user", "assistant") and (m.get("content") or "").strip()
            for m in self.messages
        )

    def touch(self) -> None:
        self.updated = _now()

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "id": self.id,
            "title": self.title,
            "mode": self.mode,
            "created": self.created,
            "updated": self.updated,
            "title_generated": self.title_generated,
            "messages": self.messages,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex),
            title=str(data.get("title") or "New chat"),
            mode=str(data.get("mode") or "chat"),
            created=str(data.get("created") or _now()),
            updated=str(data.get("updated") or data.get("created") or _now()),
            messages=list(data.get("messages") or []),
            title_generated=bool(data.get("title_generated")),
        )


class SessionStore:
    def __init__(self, directory: Path = SESSIONS_DIR) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, session_id: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_-]+", "", session_id) or uuid.uuid4().hex
        return self.directory / f"{safe}.json"

    def create(self, mode: str) -> Session:
        # Deliberately NOT saved yet: an untouched draft must not appear as an
        # empty "New chat" row in the sidebar (ChatGPT only files a chat once
        # it has its first message). Callers persist via save() after the
        # first exchange, and touch() updates timestamps then.
        return Session(
            id=uuid.uuid4().hex,
            title="New chat",
            mode=mode,
            created=_now(),
            updated=_now(),
        )

    def save(self, session: Session) -> bool:
        session.touch()
        try:
            payload = json.dumps(session.to_dict(), ensure_ascii=False, indent=2)
            self._path(session.id).write_text(payload, encoding="utf-8")
            return True
        except OSError:
            return False

    def load(self, session_id: str) -> Session | None:
        path = self._path(session_id)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        return Session.from_dict(data)

    def list(self) -> list[Session]:
        sessions: list[Session] = []
        for path in self.directory.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict):
                sessions.append(Session.from_dict(data))
        sessions.sort(key=lambda s: s.updated, reverse=True)
        return sessions

    def matches(self, session: Session, query: str) -> bool:
        """True when query appears in the title or any message (sidebar search)."""
        q = (query or "").strip().lower()
        if not q:
            return True
        if q in (session.title or "").lower():
            return True
        return any(q in str(m.get("content", "")).lower() for m in session.messages)

    def search_snippet(self, session: Session, query: str) -> str:
        """Short context snippet around the first content match, for search results."""
        q = (query or "").strip().lower()
        if not q:
            return ""
        for m in session.messages:
            content = str(m.get("content", ""))
            pos = content.lower().find(q)
            if pos >= 0:
                start = max(0, pos - 32)
                end = min(len(content), pos + len(q) + 48)
                snippet = " ".join(content[start:end].split())
                return ("…" if start else "") + snippet + ("…" if end < len(content) else "")
        return ""

    def delete(self, session_id: str) -> None:
        try:
            self._path(session_id).unlink()
        except OSError:
            pass

    def rename(self, session_id: str, title: str) -> None:
        session = self.load(session_id)
        if session is None:
            return
        session.title = clean_title(title) or session.title
        session.title_generated = True
        self.save(session)
