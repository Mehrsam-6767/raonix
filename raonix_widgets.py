# -*- coding: utf-8 -*-
"""Rounded, minimal Tk widgets for Raonix."""

from __future__ import annotations

import tkinter as tk
from typing import Callable


def _round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kwargs):
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class PillButton(tk.Canvas):
    """Smooth pill-shaped push button."""

    def __init__(
        self,
        parent,
        text: str,
        command: Callable[[], None] | None = None,
        *,
        bg: str = "#18181b",
        fg: str = "#f4f4f5",
        hover_bg: str = "#2dd4bf",
        hover_fg: str = "#0b1220",
        active_bg: str | None = None,
        active_fg: str = "#ffffff",
        font=None,
        padx: int = 16,
        pady: int = 8,
        bold: bool = False,
        **kwargs,
    ):
        family = font or ("TkDefaultFont", 10, "bold" if bold else "normal")
        self._font = family if isinstance(family, tuple) else (family, 10)
        if bold and len(self._font) == 2:
            self._font = (self._font[0], self._font[1], "bold")
        tk.Canvas.__init__(self, parent, highlightthickness=0, bd=0, **kwargs)
        self._text = text
        self._command = command
        self._bg = bg
        self._fg = fg
        self._hover_bg = hover_bg
        self._hover_fg = hover_fg
        self._active_bg = active_bg or hover_bg
        self._active_fg = active_fg
        self._padx = padx
        self._pady = pady
        self._pressed = False
        self._enabled = True
        self._ids = {}
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.configure(cursor="hand2")
        self._redraw()

    def configure(self, **kwargs):
        if "state" in kwargs:
            self._enabled = str(kwargs.pop("state")) != "disabled"
        if "text" in kwargs:
            self._text = kwargs.pop("text")
        if "bg" in kwargs:
            self._bg = kwargs.pop("bg")
        if "fg" in kwargs:
            self._fg = kwargs.pop("fg")
        if "hover_bg" in kwargs:
            self._hover_bg = kwargs.pop("hover_bg")
        if "hover_fg" in kwargs:
            self._hover_fg = kwargs.pop("hover_fg")
        tk.Canvas.configure(self, **kwargs)
        self._redraw()

    def _redraw(self):
        self.delete("all")
        w, h = max(self.winfo_width(), 40), max(self.winfo_height(), 28)
        if self._pressed and self._enabled:
            fill, color = self._active_bg, self._active_fg
        elif str(self.cget("cursor")) == "hand2" and self._hover:
            fill, color = self._hover_bg, self._hover_fg
        else:
            fill, color = self._bg, self._fg
        if not self._enabled:
            fill, color = "#3f3f46", "#a1a1aa"
        self._ids["pill"] = _round_rect(self, 2, 2, w - 2, h - 2, (h - 4) / 2, fill=fill, outline="")
        self._ids["label"] = self.create_text(
            w / 2, h / 2, text=self._text, fill=color, font=self._font,
        )

    _hover = False

    def _on_enter(self, _e):
        if not self._enabled:
            return
        self._hover = True
        self._redraw()

    def _on_leave(self, _e):
        self._hover = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e):
        if not self._enabled:
            return
        self._pressed = True
        self._redraw()

    def _on_release(self, _e):
        if not self._enabled:
            return
        self._pressed = False
        self._redraw()
        if callable(self._command):
            self._command()