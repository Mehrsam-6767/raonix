# -*- coding: utf-8 -*-
"""Lightweight Markdown renderer for the Raonix Tk text widget.

Raonix runs on the Python standard library only, so this module parses the
subset of Markdown that matters for assistant replies (headings, emphasis,
lists, quotes, links, fenced code and tables) and renders it directly into a
``tk.Text`` widget using tags, without any third-party dependency.

Persian/Arabic text is shaped and bidi-ordered through ``raonix_rtl.to_visual``
while retaining logical text for copy, memory and export.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from raonix_rtl import is_rtl, to_visual

# --------------------------------------------------------------------- regex --
FENCE_RE = re.compile(r"^\s*```([\w+#.-]*)\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
HR_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d{1,3}[.)])\s+(.*)$")
QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
ITALIC_RE = re.compile(r"(?<![*\w])([*_])(?!\s)(.+?)(?<!\s)\1(?!\*)")
CODE_RE = re.compile(r"`([^`]+)`")
STRIKE_RE = re.compile(r"~~(.+?)~~")


@dataclass
class Block:
    kind: str
    text: str = ""
    level: int = 0
    lang: str = ""
    lines: list[str] = field(default_factory=list)
    ordered: bool = False
    start: int = 1
    rows: list[list[str]] = field(default_factory=list)


@dataclass
class Span:
    start: int
    end: int
    tags: tuple[str, ...]
    url: str = ""


# ------------------------------------------------------------------- parsing --
def parse_blocks(text: str) -> list[Block]:
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[Block] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        fence = FENCE_RE.match(line)
        if fence:
            lang = fence.group(1) or ""
            body: list[str] = []
            i += 1
            while i < len(lines) and not FENCE_RE.match(lines[i]):
                body.append(lines[i])
                i += 1
            i += 1
            blocks.append(Block("code", lang=lang, lines=body))
            continue
        heading = HEADING_RE.match(line)
        if heading:
            blocks.append(Block("heading", text=heading.group(2), level=len(heading.group(1))))
            i += 1
            continue
        if HR_RE.match(line):
            blocks.append(Block("hr"))
            i += 1
            continue
        # table: this line has pipes and the next line is a separator
        if "|" in line and i + 1 < len(lines) and TABLE_SEP_RE.match(lines[i + 1]):
            rows: list[list[str]] = [_split_row(line)]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_split_row(lines[i]))
                i += 1
            blocks.append(Block("table", rows=rows))
            continue
        if QUOTE_RE.match(line):
            body = []
            while i < len(lines) and QUOTE_RE.match(lines[i]):
                body.append(QUOTE_RE.match(lines[i]).group(1))
                i += 1
            blocks.append(Block("quote", text="\n".join(body)))
            continue
        item = LIST_RE.match(line)
        if item:
            indent = len(item.group(1).expandtabs(4))
            ordered = item.group(2)[0].isdigit()
            start = int(re.sub(r"\D", "", item.group(2)) or "1")
            items: list[str] = []
            while i < len(lines):
                m = LIST_RE.match(lines[i])
                if not m:
                    break
                items.append(m.group(3))
                i += 1
            blocks.append(Block("list", lines=items, ordered=ordered, start=start, level=indent // 2))
            continue
        # paragraph: gather until a blank line or another block starter
        body = []
        while i < len(lines):
            current = lines[i]
            if not current.strip():
                break
            if (
                FENCE_RE.match(current)
                or HEADING_RE.match(current)
                or HR_RE.match(current)
                or QUOTE_RE.match(current)
                or LIST_RE.match(current)
                or (i + 1 < len(lines) and "|" in current and TABLE_SEP_RE.match(lines[i + 1]))
            ):
                break
            body.append(current)
            i += 1
        if body:
            blocks.append(Block("paragraph", text="\n".join(body)))
        else:
            i += 1
    return blocks


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [cell.strip() for cell in line.split("|")]


def parse_inline(text: str) -> tuple[str, list[Span]]:
    """Strip inline markers and return ``(display_text, spans)``.

    Spans index the returned display text, so the widget never shows raw
    Markdown punctuation such as ``**`` or backticks.
    """
    out: list[str] = []
    spans: list[Span] = []
    i = 0
    length = len(text)
    out_len = 0

    def emit(segment: str, tag: str | None = None, url: str = "") -> None:
        nonlocal out_len
        if not segment:
            return
        start = out_len
        out.append(segment)
        out_len += len(segment)
        if tag:
            spans.append(Span(start, out_len, (tag,), url))

    while i < length:
        char = text[i]
        if char == "`":
            close = text.find("`", i + 1)
            if close != -1:
                emit(text[i + 1:close], "md_code")
                i = close + 1
                continue
        if text.startswith("**", i) or text.startswith("__", i):
            marker = text[i:i + 2]
            close = text.find(marker, i + 2)
            if close != -1 and close > i + 2:
                emit(text[i + 2:close], "md_bold")
                i = close + 2
                continue
        if text.startswith("~~", i):
            close = text.find("~~", i + 2)
            if close != -1 and close > i + 2:
                emit(text[i + 2:close], "md_strike")
                i = close + 2
                continue
        if char == "[":
            match = LINK_RE.match(text, i)
            if match:
                emit(match.group(1), "md_link", url=match.group(2))
                i = match.end()
                continue
        if char in "*_":
            close = text.find(char, i + 1)
            if close != -1 and close > i + 1:
                emit(text[i + 1:close], "md_italic")
                i = close + 1
                continue
        emit(char)
        i += 1
    return "".join(out), spans


def strip_markup(text: str) -> str:
    return parse_inline(text)[0]


# ----------------------------------------------------------------- rendering --
class MarkdownView:
    """Render Markdown into a Tk text widget with pre-created tags."""

    def __init__(self, widget, *, family: str, mono: str, ink: str, muted: str,
                 accent: str, card: str, border: str, rtl_tag: str = "rtl",
                 dark: bool = False) -> None:
        self.widget = widget
        self.family = family
        self.mono = mono
        self.ink = ink
        self.muted = muted
        self.accent = accent
        self.card = card
        self.border = border
        self.rtl_tag = rtl_tag
        self.dark = dark
        self._configured = False
        # Interactive ranges filled during render(): (start, end, payload).
        # Links -> url, code copies -> code text. Widget indices stay valid
        # until the chat is fully re-rendered (see ChatApp._render_all).
        self.links: list[tuple[str, str, str]] = []
        self.code_copies: list[tuple[str, str, str]] = []

    def reset_interactive(self) -> None:
        self.links.clear()
        self.code_copies.clear()

    # ------------------------------------------------------------- tags ----
    def configure_tags(self) -> None:
        if self._configured:
            return
        w = self.widget
        f, m = self.family, self.mono
        w.tag_configure("md_h1", font=(f, 17, "bold"), foreground=self.ink,
                        spacing1=14, spacing3=6)
        w.tag_configure("md_h2", font=(f, 14, "bold"), foreground=self.ink,
                        spacing1=12, spacing3=4)
        w.tag_configure("md_h3", font=(f, 12, "bold"), foreground=self.ink,
                        spacing1=10, spacing3=3)
        w.tag_configure("md_h4", font=(f, 11, "bold"), foreground=self.muted,
                        spacing1=8, spacing3=2)
        w.tag_configure("md_p", font=(f, 11), foreground=self.ink, spacing3=4,
                        lmargin1=4, lmargin2=4)
        w.tag_configure("md_bold", font=(f, 11, "bold"))
        w.tag_configure("md_italic", font=(f, 11, "italic"))
        w.tag_configure("md_strike", overstrike=True)
        code_bg = "#1f2937" if self.dark else "#eef2f7"
        block_bg = "#111827" if self.dark else "#f6f8fb"
        w.tag_configure("md_code", font=(m, 10), background=code_bg,
                        foreground=self.ink)
        w.tag_configure("md_link", foreground="#60a5fa" if self.dark else "#2563eb",
                        underline=True)
        w.tag_configure("md_code_copy", font=(f, 9), foreground=self.accent,
                        underline=True, spacing3=6)
        w.tag_configure("md_quote", font=(f, 11, "italic"), foreground=self.muted,
                        lmargin1=18, lmargin2=18, spacing3=4)
        w.tag_configure("md_list", font=(f, 11), foreground=self.ink,
                        lmargin1=14, lmargin2=30, spacing3=2)
        w.tag_configure("md_code_block", font=(m, 10), background=block_bg,
                        foreground=self.ink, lmargin1=12, lmargin2=12,
                        rmargin=12, spacing1=2, spacing3=2)
        w.tag_configure("md_code_lang", font=(m, 9, "bold"), foreground=self.muted,
                        background=block_bg, lmargin1=12, spacing1=6)
        table_bg = "#111827" if self.dark else "#fbfcfe"
        head_bg = "#1f2937" if self.dark else "#eef2f7"
        w.tag_configure("md_table", font=(m, 9), foreground=self.ink,
                        background=table_bg, lmargin1=12, lmargin2=12)
        w.tag_configure("md_table_head", font=(m, 9, "bold"), foreground=self.ink,
                        background=head_bg, lmargin1=12, lmargin2=12)
        w.tag_configure("md_hr", foreground=self.border, font=(f, 8), spacing1=6,
                        spacing3=6)
        self._configured = True

    # ---------------------------------------------------------- helpers ----
    def _emit_line(self, logical: str, base: tuple[str, ...],
                   spans: list[Span] | None = None, shape: bool = True) -> None:
        """Insert one logical line, shaping RTL text and applying spans."""
        w = self.widget
        spans = spans or []
        if shape:
            visual, l2v, _ = to_visual(logical)
        else:
            visual, l2v = logical, list(range(len(logical) + 1))
        start = w.index("end-1c")
        w.insert("end", visual, base)
        if shape and is_rtl(logical):
            w.tag_add(self.rtl_tag, start, "end-1c")
        for span in spans:
            indexes = [
                l2v[i] for i in range(span.start, min(span.end, len(l2v)))
                if 0 <= i < len(l2v)
            ]
            if not indexes:
                continue
            lo, hi = min(indexes), max(indexes) + 1
            w.tag_add(span.tags[0], f"{start}+{lo}c", f"{start}+{hi}c")
            if span.url and "md_link" in span.tags:
                self.links.append((f"{start}+{lo}c", f"{start}+{hi}c", span.url))
        w.insert("end", "\n", base)

    def _inline(self, text: str, base: tuple[str, ...], extra: str) -> None:
        display, spans = parse_inline(text)
        # Add the block-level tag to every span as well.
        for span in spans:
            span.tags = span.tags + (extra,)
        self._emit_line(display, base, spans)

    # ------------------------------------------------------------ render ----
    def render(self, text: str, *, base_tag: str = "assistant") -> None:
        self.configure_tags()
        for block in parse_blocks(text):
            if block.kind == "heading":
                tag = {1: "md_h1", 2: "md_h2", 3: "md_h3"}.get(block.level, "md_h4")
                display, spans = parse_inline(block.text)
                self._emit_line(display, (base_tag, tag), spans)
            elif block.kind == "paragraph":
                body = block.text.split("\n")
                for index, line in enumerate(body):
                    # A hard line break inside a paragraph keeps its content.
                    self._inline(line, (base_tag, "md_p"), "md_p")
            elif block.kind == "code":
                w = self.widget
                if block.lang:
                    w.insert("end", f" {block.lang}\n", (base_tag, "md_code_lang"))
                for line in block.lines or [""]:
                    w.insert("end", line + "\n", (base_tag, "md_code_block"))
                code_text = "\n".join(block.lines or [""])
                if code_text.strip():
                    cstart = w.index("end-1c")
                    w.insert("end", "Copy code\n", (base_tag, "md_code_copy"))
                    self.code_copies.append(
                        (cstart, w.index("end-1c"), code_text))
            elif block.kind == "quote":
                for line in block.text.split("\n"):
                    display, spans = parse_inline(line)
                    for span in spans:
                        span.start += 2
                        span.end += 2
                    self._emit_line("▏ " + display, (base_tag, "md_quote"), spans)
            elif block.kind == "list":
                for index, item in enumerate(block.lines):
                    marker = f"{block.start + index}." if block.ordered else "•"
                    self._emit_line(f"{marker}  {strip_markup(item)}",
                                    (base_tag, "md_list"))
            elif block.kind == "table":
                self._render_table(block.rows, base_tag)
            elif block.kind == "hr":
                w = self.widget
                w.insert("end", "─" * 52 + "\n", (base_tag, "md_hr"))
        self.widget.insert("end", "\n", (base_tag,))

    def _render_table(self, rows: list[list[str]], base_tag: str) -> None:
        """Render a clean aligned table: shaded header, rule, wrapped cells.

        Long cell text wraps onto extra lines instead of being truncated, so
        nothing the model said is silently cut off.
        """
        if not rows:
            return
        import textwrap

        columns = max(len(row) for row in rows)
        cleaned = [
            [to_visual(strip_markup(cell))[0] for cell in row]
            for row in rows
        ]
        widths = [0] * columns
        for row in cleaned:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        widths = [min(max(w, 3), 30) for w in widths]
        total = sum(widths) + 2 * (columns - 1)
        w = self.widget
        for row_index, row in enumerate(cleaned):
            wrapped: list[list[str]] = []
            for i in range(columns):
                cell = row[i] if i < len(row) else ""
                lines = textwrap.wrap(
                    cell, width=widths[i], break_long_words=True,
                    break_on_hyphens=False, replace_whitespace=False,
                    drop_whitespace=True,
                ) or [""]
                wrapped.append(lines)
            tag = "md_table_head" if row_index == 0 else "md_table"
            height = max(len(lines) for lines in wrapped)
            for sub in range(height):
                cells = [
                    (wrapped[i][sub] if sub < len(wrapped[i]) else "").ljust(widths[i])
                    for i in range(columns)
                ]
                w.insert("end", "  ".join(cells).rstrip() + "\n", (base_tag, tag))
            if row_index == 0:
                w.insert("end", "─" * total + "\n", (base_tag, "md_table_head"))


def looks_like_code(text: str) -> bool:
    """Heuristic used to notice code the model forgot to fence."""
    lines = [line for line in (text or "").splitlines() if line.strip()]
    if len(lines) < 2:
        return False
    signals = 0
    for line in lines:
        stripped = line.strip()
        if stripped.endswith(("{", "}", ";", ":")) and not stripped.endswith("::"):
            signals += 1
        if re.search(r"\b(def|class|function|const|let|var|import|return|if|for|while|SELECT|FROM|fn|pub)\b", stripped):
            signals += 1
        if re.match(r"^\s{2,}\S", line):
            signals += 1
    return signals >= max(3, len(lines) // 2)


def wrap_bare_code(text: str) -> str:
    """If a whole reply looks like code but has no fence, fence it."""
    if "```" in (text or ""):
        return text
    if looks_like_code(text):
        return "```\n" + text.rstrip() + "\n```\n"
    return text
