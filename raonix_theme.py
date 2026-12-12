# -*- coding: utf-8 -*-
"""Visual design tokens and ttk styling for Raonix 2.x."""

from __future__ import annotations

from tkinter import ttk

# Grok-inspired polish: deep neutrals, teal accent glow, subtle magic highlights.
_LIGHT = {
    "BG": "#f6f7fb",
    "SURFACE": "#eef0f6",
    "CARD": "#ffffff",
    "BORDER": "#e2e6ef",
    "INK": "#0b1220",
    "MUTED": "#5c6778",
    "ACCENT": "#0d9488",
    "ACCENT_HOVER": "#0f766e",
    "ACCENT_SOFT": "#ccfbf1",
    "MAGIC": "#7c3aed",
    "SIDEBAR_BG": "#0f1419",
    "SIDEBAR_SURFACE": "#1a2332",
    "SIDEBAR_INK": "#f8fafc",
    "SIDEBAR_MUTED": "#94a3b8",
    "USER_BUBBLE": "#e6f4f1",
    "COMPOSER_RING": "#cbd5e1",
    "READY_OK": "#16a34a",
    "READY_WAIT": "#d97706",
    "READY_ERR": "#dc2626",
}

_DARK = {
    "BG": "#09090b",
    "SURFACE": "#111114",
    "CARD": "#18181b",
    "BORDER": "#2e2e35",
    "INK": "#f4f4f5",
    "MUTED": "#a1a1aa",
    "ACCENT": "#2dd4bf",
    "ACCENT_HOVER": "#14b8a6",
    "ACCENT_SOFT": "#134e4a",
    "MAGIC": "#c4b5fd",
    "SIDEBAR_BG": "#050506",
    "SIDEBAR_SURFACE": "#141417",
    "SIDEBAR_INK": "#fafafa",
    "SIDEBAR_MUTED": "#a1a1aa",
    "USER_BUBBLE": "#1e3a38",
    "COMPOSER_RING": "#3f3f46",
    "READY_OK": "#4ade80",
    "READY_WAIT": "#fbbf24",
    "READY_ERR": "#f87171",
}

COLOR_NAMES = (
    "BG", "SURFACE", "CARD", "BORDER", "INK", "MUTED", "ACCENT", "ACCENT_HOVER",
    "ACCENT_SOFT", "MAGIC", "SIDEBAR_BG", "SIDEBAR_SURFACE", "SIDEBAR_INK",
    "SIDEBAR_MUTED", "USER_BUBBLE", "COMPOSER_RING", "READY_OK", "READY_WAIT",
    "READY_ERR",
)


def palette(dark: bool) -> dict[str, str]:
    return _DARK if dark else _LIGHT


def push_palette(target: dict, dark: bool) -> bool:
    """Copy palette into a module namespace dict (e.g. raonix globals)."""
    p = palette(dark)
    for key in COLOR_NAMES:
        target[key] = p[key]
    target["THEME_DARK"] = dark
    return dark


def configure_ttk_styles(style: ttk.Style, family: str, p: dict[str, str]) -> None:
    if "clam" in style.theme_names():
        style.theme_use("clam")
    bg, card, ink, muted, accent, hover = (
        p["BG"], p["CARD"], p["INK"], p["MUTED"], p["ACCENT"], p["ACCENT_HOVER"],
    )
    style.configure(".", background=bg, foreground=ink, font=(family, 10))
    style.configure("TFrame", background=bg)
    style.configure("Surface.TFrame", background=p["SURFACE"])
    style.configure("Card.TFrame", background=card)
    style.configure("TLabel", background=bg, foreground=ink)
    style.configure("Card.TLabel", background=card, foreground=ink)
    style.configure("Sub.TLabel", background=bg, font=(family, 10), foreground=muted)
    style.configure("Tiny.TLabel", background=bg, font=(family, 9), foreground=muted)
    style.configure("CardTiny.TLabel", background=card, font=(family, 9), foreground=muted)
    style.configure("Field.TLabel", background=card, font=(family, 10, "bold"), foreground=ink)
    style.configure("Title.TLabel", background=bg, font=(family, 22, "bold"), foreground=ink)
    style.configure("Soft.TButton", padding=(12, 7))
    style.configure("TButton", padding=(10, 6))
    style.configure("TCheckbutton", background=card, foreground=ink)
    style.map("TCheckbutton", background=[("active", card)])
    style.configure("TCombobox", padding=5)
    style.configure(
        "Accent.TButton",
        background=accent,
        foreground="#ffffff",
        font=(family, 10, "bold"),
        padding=(18, 9),
    )
    style.map(
        "Accent.TButton",
        background=[("active", hover), ("!disabled", accent)],
        foreground=[("!disabled", "#ffffff")],
    )
    style.configure("Magic.TButton", background=p["MAGIC"], foreground="#ffffff", padding=(14, 8))
    style.map("Magic.TButton", background=[("active", p["MAGIC"]), ("!disabled", p["MAGIC"])])


def flat_button_kw(
    p: dict[str, str],
    *,
    bg_key: str = "CARD",
    fg_key: str = "INK",
    hover_key: str = "BORDER",
    active_fg: str = "#ffffff",
    bold: bool = False,
    family: str = "TkDefaultFont",
    size: int = 10,
) -> dict:
    font = (family, size, "bold") if bold else (family, size)
    return {
        "bg": p[bg_key],
        "fg": p[fg_key],
        "activebackground": p[hover_key],
        "activeforeground": active_fg if bg_key == "ACCENT" else p[fg_key],
        "relief": "flat",
        "bd": 0,
        "cursor": "hand2",
        "font": font,
        "highlightthickness": 0,
    }