# -*- coding: utf-8 -*-
"""Hands-free workspace tools for Raonix Work mode.

The model calls tools with a small fenced JSON protocol. All paths are kept
inside a single workspace directory, shell commands have a denylist and a
timeout, and every result is truncated before it goes back into the prompt.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

TOOL_NAMES = {
    "list_files",
    "read_file",
    "write_file",
    "append_file",
    "make_dir",
    "delete_path",
    "move_path",
    "search_files",
    "grep",
    "run_command",
    "finish",
}

MAX_FILE_BYTES = 200_000
MAX_OUTPUT_CHARS = 16_000
MAX_LIST_ENTRIES = 250

DANGEROUS = re.compile(
    r"(?:^|[;&|]\s*)(?:sudo|su|doas|mkfs|fdisk|parted|shutdown|reboot|poweroff|halt)\b"
    r"|\bdd\s+if="
    r"|\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?[a-zA-Z]*\s+(?:\.|\./|\*|\.\.)(?:\s|$)"
    r"|\brm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s+(?:\.|\./|\*|\.\.)(?:\s|$)"
    r"|\bfind\b[^\n]*\s-delete\b"
    r"|\bchmod\s+-R\s+777\s+/"
    r"|\bchown\s+-R\s+[^ ]+\s+/"
    r"|\b(?:curl|wget)\b[^|]*\|\s*(?:bash|sh)\b"
    r"|\bgit\s+reset\s+--hard\b"
    r"|\bgit\s+clean\s+-[a-zA-Z]*f"
    r"|:\(\)\s*\{",
    re.IGNORECASE,
)

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".mypy_cache", ".pytest_cache", ".ruff_cache",
}


class ToolError(Exception):
    pass


@dataclass
class ToolCall:
    name: str
    args: dict


def _as_call(obj) -> ToolCall | None:
    if not isinstance(obj, dict):
        return None
    name = obj.get("tool") or obj.get("name") or obj.get("function")
    if isinstance(name, dict):
        name = name.get("name")
    args = obj.get("args")
    if args is None:
        args = obj.get("arguments")
    if args is None:
        args = obj.get("parameters")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            args = {}
    if not isinstance(args, dict):
        args = {}
    if not isinstance(name, str):
        return None
    name = name.strip()
    if name not in TOOL_NAMES:
        return None
    return ToolCall(name=name, args=args)


def parse_tool_calls(text: str) -> list[ToolCall]:
    """Extract tool calls from fenced blocks or standalone JSON objects."""
    calls: list[ToolCall] = []
    for match in re.finditer(r"```(?:tool|json)?\s*\n(.*?)```", text or "", re.S):
        body = match.group(1).strip()
        if not body:
            continue
        try:
            obj = json.loads(body)
        except json.JSONDecodeError:
            for candidate in re.finditer(r"\{.*?\}", body, re.S):
                try:
                    parsed = json.loads(candidate.group(0))
                except json.JSONDecodeError:
                    continue
                call = _as_call(parsed)
                if call:
                    calls.append(call)
            continue
        if isinstance(obj, list):
            for item in obj:
                call = _as_call(item)
                if call:
                    calls.append(call)
        else:
            call = _as_call(obj)
            if call:
                calls.append(call)
    if calls:
        return calls
    # Some models emit a bare JSON object without a fence.
    for line in (text or "").splitlines():
        line = line.strip().strip("`")
        if not (line.startswith("{") and line.endswith("}")):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        call = _as_call(obj)
        if call:
            calls.append(call)
    return calls


def _trim(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… truncated ({len(text) - limit} more characters)"


def _human_size(num: int) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if abs(num) < 1024:
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TiB"


def summarize_call(call: ToolCall) -> str:
    """One-line human summary of a tool call, for approval dialogs."""
    args = call.args or {}
    parts = []
    for key in ("path", "src", "dst", "command", "pattern"):
        if args.get(key):
            parts.append(f"{key}={args[key]}")
    if call.name in ("write_file", "append_file"):
        content = str(args.get("content", ""))
        parts.append(f"{len(content)} characters")
        if parts and str(args.get("path", "")).endswith((".py", ".txt", ".md")):
            pass
    return " · ".join(str(p) for p in parts) if parts else call.name


def workspace_tree(workspace: Path, limit: int = 80) -> str:
    workspace = workspace.resolve()
    lines: list[str] = []
    try:
        for root, dirs, files in os.walk(workspace):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            rel = Path(root).relative_to(workspace)
            depth = 0 if str(rel) == "." else len(rel.parts)
            if depth > 3:
                dirs[:] = []
                continue
            if str(rel) != ".":
                lines.append("  " * (depth - 1) + f"{rel.name}/")
            for name in sorted(files)[:20]:
                if name.startswith("."):
                    continue
                lines.append("  " * depth + name)
                if len(lines) >= limit:
                    lines.append("  …")
                    return "\n".join(lines)
    except OSError:
        pass
    return "\n".join(lines) or "(empty workspace)"


# Tools that change the user's files or run code must be approved first.
MUTATING_TOOLS = {"write_file", "append_file", "make_dir", "delete_path", "move_path", "run_command"}


class AgentTools:
    """Execute tools inside one workspace directory.

    ``approver`` (optional) is called with a ToolCall before any mutating or
    shell tool runs; it must return True to allow the action. When an approver
    is supplied and denies (or no approver decision is given), nothing runs.
    """

    def __init__(self, workspace: Path, allow_shell: bool = True, command_timeout: int = 90,
                 approver=None) -> None:
        self.workspace = Path(workspace).expanduser().resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.allow_shell = allow_shell
        self.command_timeout = command_timeout
        self.approver = approver

    # ------------------------------------------------------------- paths ----

    def _resolve(self, path: str | None) -> Path:
        raw = (path or ".").strip()
        if not raw:
            raw = "."
        candidate = Path(raw).expanduser()
        if candidate.is_absolute():
            raise ToolError("Use a path relative to the workspace, not an absolute path.")
        resolved = (self.workspace / candidate).resolve()
        if resolved != self.workspace and not resolved.is_relative_to(self.workspace):
            raise ToolError("That path is outside the workspace.")
        return resolved

    def _rel(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.workspace)) or "."
        except ValueError:
            return str(path)

    # ------------------------------------------------------------ execute ----

    def execute(self, call: ToolCall) -> tuple[bool, str]:
        method = getattr(self, f"tool_{call.name}", None)
        if method is None:
            return False, f"Unknown tool: {call.name}"
        if call.name in MUTATING_TOOLS and self.approver is not None:
            try:
                approved = bool(self.approver(call))
            except Exception:
                approved = False
            if not approved:
                return False, (
                    f"Not done: you declined `{call.name}` "
                    f"({summarize_call(call)}). The file/command was not touched."
                )
        try:
            result = method(**call.args)
        except TypeError as exc:
            return False, f"Bad arguments for {call.name}: {exc}"
        except ToolError as exc:
            return False, str(exc)
        except Exception as exc:  # keep the agent alive on unexpected errors
            return False, f"{type(exc).__name__}: {exc}"
        return True, _trim(str(result))

    # -------------------------------------------------------------- tools ----

    def tool_list_files(self, path: str = ".", recursive: bool = False) -> str:
        target = self._resolve(path)
        if not target.exists():
            raise ToolError(f"No such path: {self._rel(target)}")
        entries: list[str] = []
        iterator = target.rglob("*") if recursive else target.iterdir()
        for item in sorted(iterator, key=lambda p: (not p.is_dir(), str(p).lower())):
            if any(part in SKIP_DIRS for part in item.relative_to(self.workspace).parts):
                continue
            rel = self._rel(item)
            if item.is_dir():
                entries.append(f"{rel}/")
            else:
                try:
                    size = _human_size(item.stat().st_size)
                except OSError:
                    size = "?"
                entries.append(f"{rel}  ({size})")
            if len(entries) >= MAX_LIST_ENTRIES:
                entries.append("… more entries omitted")
                break
        return "\n".join(entries) or "(empty)"

    def tool_read_file(self, path: str, start: int = 1, limit: int = 800) -> str:
        target = self._resolve(path)
        if not target.is_file():
            raise ToolError(f"Not a file: {self._rel(target)}")
        if target.stat().st_size > MAX_FILE_BYTES:
            raise ToolError(
                f"File is {_human_size(target.stat().st_size)}; read it in smaller parts."
            )
        try:
            text = target.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ToolError(str(exc)) from exc
        lines = text.splitlines()
        start = max(1, int(start))
        limit = max(1, min(int(limit), 2000))
        chunk = lines[start - 1 : start - 1 + limit]
        body = "\n".join(f"{start + i:>5}  {line}" for i, line in enumerate(chunk))
        header = f"{self._rel(target)}  ({len(lines)} lines)"
        if start > 1 or start - 1 + limit < len(lines):
            header += f" · showing lines {start}-{start - 1 + len(chunk)}"
        return f"{header}\n{body}"

    def tool_write_file(self, path: str, content: str) -> str:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")
        return f"Wrote {len(str(content))} characters to {self._rel(target)}."

    def tool_append_file(self, path: str, content: str) -> str:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write(str(content))
        return f"Appended {len(str(content))} characters to {self._rel(target)}."

    def tool_make_dir(self, path: str) -> str:
        target = self._resolve(path)
        target.mkdir(parents=True, exist_ok=True)
        return f"Created directory {self._rel(target)}."

    def tool_delete_path(self, path: str, recursive: bool = False) -> str:
        target = self._resolve(path)
        if target == self.workspace:
            raise ToolError("Refusing to delete the workspace root.")
        if not target.exists():
            raise ToolError(f"No such path: {self._rel(target)}")
        if target.is_dir():
            if any(target.iterdir()) and not recursive:
                raise ToolError("Directory is not empty. Pass recursive=true to delete it.")
            shutil.rmtree(target) if recursive else target.rmdir()
        else:
            target.unlink()
        return f"Deleted {self._rel(target)}."

    def tool_move_path(self, src: str, dst: str) -> str:
        source = self._resolve(src)
        destination = self._resolve(dst)
        if not source.exists():
            raise ToolError(f"No such path: {self._rel(source)}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))
        return f"Moved {self._rel(source)} to {self._rel(destination)}."

    def tool_search_files(self, pattern: str, path: str = ".") -> str:
        target = self._resolve(path)
        pattern = (pattern or "").strip()
        if not pattern:
            raise ToolError("Provide a glob or substring pattern.")
        matches: list[str] = []
        for item in target.rglob("*"):
            if any(part in SKIP_DIRS for part in item.relative_to(self.workspace).parts):
                continue
            rel = self._rel(item)
            if pattern in rel or item.match(pattern):
                matches.append(rel)
            if len(matches) >= MAX_LIST_ENTRIES:
                break
        return "\n".join(matches) or "(no matches)"

    def tool_grep(self, pattern: str, path: str = ".", ignore_case: bool = True) -> str:
        target = self._resolve(path)
        try:
            regex = re.compile(pattern, re.IGNORECASE if ignore_case else 0)
        except re.error as exc:
            raise ToolError(f"Invalid regular expression: {exc}") from exc
        hits: list[str] = []
        files = [target] if target.is_file() else target.rglob("*")
        for item in files:
            if not item.is_file() or item.stat().st_size > MAX_FILE_BYTES:
                continue
            if any(part in SKIP_DIRS for part in item.relative_to(self.workspace).parts):
                continue
            try:
                for number, line in enumerate(item.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if regex.search(line):
                        hits.append(f"{self._rel(item)}:{number}: {line.strip()[:240]}")
                        if len(hits) >= 200:
                            return "\n".join(hits) + "\n… more matches omitted"
            except OSError:
                continue
        return "\n".join(hits) or "(no matches)"

    def tool_run_command(self, command: str, cwd: str = ".") -> str:
        if not self.allow_shell:
            raise ToolError("Shell commands are disabled in Settings.")
        command = (command or "").strip()
        if not command:
            raise ToolError("Provide a command.")
        if DANGEROUS.search(command):
            raise ToolError("Blocked: that command looks destructive.")
        workdir = self._resolve(cwd)
        if not workdir.is_dir():
            raise ToolError(f"Not a directory: {self._rel(workdir)}")
        env = os.environ.copy()
        env.setdefault("PYTHONUNBUFFERED", "1")
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(workdir),
                capture_output=True,
                text=True, encoding="utf-8", errors="replace",
                timeout=self.command_timeout,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return f"Command timed out after {self.command_timeout}s."
        output = (proc.stdout or "") + (proc.stderr or "")
        output = output.strip() or "(no output)"
        return f"$ {command}\nexit code: {proc.returncode}\n{output}"

    def tool_finish(self, summary: str = "") -> str:
        return str(summary or "Task finished.")


def build_agent_system_prompt(
    workspace: Path,
    memory_block: str = "",
    extra: str = "",
    allow_shell: bool = True,
) -> str:
    tree = workspace_tree(workspace)
    shell_line = (
        "You may run shell commands with run_command."
        if allow_shell
        else "Shell commands are disabled; use file tools only."
    )
    memory = f"\nShared memory about the user:\n{memory_block}\n" if memory_block else ""
    extra_block = f"\nAdditional user instructions:\n{extra}\n" if extra else ""
    return f"""You are Raonix Work, an autonomous local agent working inside one folder on the user's computer. You are not a chatbot that only suggests code: you inspect files, edit them, run commands, and verify the result yourself.

WORKSPACE
{workspace}
{tree}

TOOL PROTOCOL
Call exactly one tool per message by replying with a fenced block and nothing else:

```tool
{{"tool": "read_file", "args": {{"path": "src/main.py"}}}}
```

After the tool result, continue. You may call tools repeatedly. When the task is complete, reply normally with a short summary and no tool block.

TOOLS
- list_files {{"path": ".", "recursive": false}}
- read_file {{"path": "file.py", "start": 1, "limit": 800}}
- write_file {{"path": "file.py", "content": "..."}}
- append_file {{"path": "file.py", "content": "..."}}
- make_dir {{"path": "folder"}}
- delete_path {{"path": "file", "recursive": false}}
- move_path {{"src": "a", "dst": "b"}}
- search_files {{"pattern": "*.py", "path": "."}}
- grep {{"pattern": "TODO", "path": ".", "ignore_case": true}}
- run_command {{"command": "python3 -m pytest", "cwd": "."}}
- finish {{"summary": "..."}}

RULES
- All paths are relative to the workspace. Never use absolute paths or `..`.
- Read a file before editing it. Make small, focused changes.
- {shell_line}
- Run tests or a quick command to verify your work when possible.
- Never run destructive system commands. The app blocks them.
- If a tool fails, read the error and try a different approach.
- Do not ask the user to run commands or edit files. Act, then report.
- Keep the final summary concise: what you changed, what you ran, and what the user should know.
{memory}{extra_block}"""
