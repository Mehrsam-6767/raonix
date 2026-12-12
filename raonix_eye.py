# -*- coding: utf-8 -*-
"""Floating anime Eye companion (Work mode) — draggable desktop overlay."""

from __future__ import annotations

import queue
import random
import threading
import tkinter as tk
from dataclasses import dataclass
from typing import Callable

EYE_STYLES = ("boy", "girl")


@dataclass
class EyeCommand:
    op: str
    args: tuple = ()


class EyeCanvas(tk.Canvas):
    """Two oversized anime eyes. Boy and girl styles look clearly different."""

    def __init__(self, parent, style: str = "boy", **kwargs):
        self.style_key = style if style in EYE_STYLES else "boy"
        w, h = self._size_for(self.style_key)
        super().__init__(
            parent, width=w, height=h, highlightthickness=0,
            bg=self._chrome()["bg"], **kwargs,
        )
        self.generating = False
        self._closed = False
        self._blink_job = None
        self._look_job = None
        self._pupil = (0.0, 0.0)
        self._draw_all()
        self._schedule_blink()
        self._schedule_look()

    @staticmethod
    def _size_for(style: str) -> tuple[int, int]:
        return (268, 148) if style == "girl" else (236, 128)

    def chrome(self) -> dict[str, str]:
        return self._chrome()

    def _chrome(self) -> dict[str, str]:
        if self.style_key == "girl":
            return {"bg": "#fff5f8", "border": "#fb7185", "ink": "#9f1239"}
        return {"bg": "#f3f8ff", "border": "#38bdf8", "ink": "#0c4a6e"}

    def set_style(self, style: str) -> None:
        if style not in EYE_STYLES:
            return
        self.style_key = style
        w, h = self._size_for(style)
        self.configure(width=w, height=h, bg=self._chrome()["bg"])
        self._draw_all()

    def set_generating(self, active: bool) -> None:
        if self.generating == active:
            return
        self.generating = active
        self._draw_all()
        self._schedule_blink()

    def _draw_all(self) -> None:
        self.delete("all")
        w, h = int(self["width"]), int(self["height"])
        bg = self._chrome()["bg"]
        self.create_rectangle(0, 0, w, h, fill=bg, outline="")
        if self.style_key == "girl":
            self._draw_girl(w, h)
        else:
            self._draw_boy(w, h)
        if self.generating:
            self.create_text(
                w / 2, h - 12, text="✦", fill=self._chrome()["ink"],
                font=("TkDefaultFont", 11, "bold"),
            )

    def _draw_girl(self, w: int, h: int) -> None:
        """Huge sparkling eyes, long lashes, pink-violet irises, heart shine."""
        cy = h * 0.46
        for side, cx in (("l", w * 0.30), ("r", w * 0.70)):
            self._girl_eye(cx, cy, side)
        # blush
        for cx in (w * 0.16, w * 0.84):
            self.create_oval(cx - 14, cy + 28, cx + 14, cy + 38, fill="#fda4af", outline="")

    def _girl_eye(self, cx: float, cy: float, side: str) -> None:
        sx, sy = self._pupil
        if self._closed:
            self.create_arc(
                cx - 46, cy - 18, cx + 46, cy + 28,
                start=0, extent=180, style="arc", width=4, outline="#4c0519",
            )
            return
        # sclera
        self.create_oval(cx - 48, cy - 36, cx + 48, cy + 34, fill="#fffafc", outline="#4c0519", width=2)
        # upper lid weight
        self.create_arc(
            cx - 50, cy - 40, cx + 50, cy + 10,
            start=0, extent=180, style="arc", width=5, outline="#4c0519",
        )
        # long upper lashes
        for i, dx in enumerate((-34, -20, -8, 6, 20, 34)):
            lift = 16 + (i % 3) * 4
            self.create_line(
                cx + dx, cy - 32, cx + dx * 1.15, cy - 32 - lift,
                fill="#4c0519", width=2, capstyle="round",
            )
        # iris rings (anime)
        self.create_oval(cx - 26 + sx, cy - 24 + sy, cx + 26 + sx, cy + 24 + sy, fill="#f9a8d4", outline="")
        self.create_oval(cx - 18 + sx, cy - 18 + sy, cx + 18 + sx, cy + 18 + sy, fill="#db2777", outline="")
        self.create_oval(cx - 11 + sx, cy - 12 + sy, cx + 11 + sx, cy + 10 + sy, fill="#831843", outline="")
        self.create_oval(cx - 6 + sx, cy - 7 + sy, cx + 6 + sx, cy + 5 + sy, fill="#1f1020", outline="")
        # heart-ish shine + sparkle
        self.create_oval(cx - 16 + sx, cy - 16 + sy, cx - 6 + sx, cy - 6 + sy, fill="#ffffff", outline="")
        self.create_oval(cx + 4 + sx, cy + 2 + sy, cx + 9 + sx, cy + 7 + sy, fill="#fce7f3", outline="")
        star = 3
        self.create_polygon(
            cx - 4, cy - 20,
            cx - 4 + star, cy - 20 + star,
            cx - 4, cy - 20 + star * 2,
            cx - 4 - star, cy - 20 + star,
            fill="#ffffff", outline="",
        )
        # tiny lower lashes
        for dx in (-16, 0, 16):
            self.create_line(cx + dx, cy + 28, cx + dx, cy + 36, fill="#9f1239", width=1)
        if side == "r":
            self.create_arc(cx - 20, cy + 8, cx + 8, cy + 26, start=200, extent=80, style="arc", outline="#fb7185", width=2)

    def _draw_boy(self, w: int, h: int) -> None:
        """Sharper cool eyes, thick brows, teal iris, short confident lid."""
        cy = h * 0.52
        for side, cx in (("l", w * 0.32), ("r", w * 0.68)):
            self._boy_eye(cx, cy, side)

    def _boy_eye(self, cx: float, cy: float, side: str) -> None:
        sx, sy = self._pupil
        # brow
        brow_y = cy - 38
        if side == "l":
            self.create_line(cx - 36, brow_y + 6, cx + 30, brow_y - 4, fill="#0f172a", width=4, capstyle="round")
        else:
            self.create_line(cx - 30, brow_y - 4, cx + 36, brow_y + 6, fill="#0f172a", width=4, capstyle="round")
        if self._closed:
            self.create_line(cx - 34, cy, cx + 34, cy, fill="#0f172a", width=4, capstyle="round")
            return
        # sharper almond sclera
        self.create_polygon(
            cx - 40, cy,
            cx - 10, cy - 22,
            cx + 36, cy - 8,
            cx + 28, cy + 16,
            cx - 8, cy + 20,
            smooth=True, fill="#f8fbff", outline="#0f172a", width=2,
        )
        # upper lid
        self.create_line(cx - 38, cy - 2, cx + 34, cy - 14, fill="#0f172a", width=4, capstyle="round")
        # iris
        self.create_oval(cx - 16 + sx, cy - 14 + sy, cx + 16 + sx, cy + 14 + sy, fill="#7dd3fc", outline="")
        self.create_oval(cx - 11 + sx, cy - 11 + sy, cx + 11 + sx, cy + 11 + sy, fill="#0284c7", outline="")
        self.create_oval(cx - 6 + sx, cy - 6 + sy, cx + 6 + sx, cy + 6 + sy, fill="#082f49", outline="")
        # one sharp highlight
        self.create_oval(cx - 10 + sx, cy - 10 + sy, cx - 4 + sx, cy - 4 + sy, fill="#ffffff", outline="")
        # lower lid
        self.create_line(cx - 28, cy + 14, cx + 24, cy + 8, fill="#0369a1", width=2, capstyle="round")

    def _schedule_blink(self) -> None:
        if self._blink_job is not None:
            try:
                self.after_cancel(self._blink_job)
            except tk.TclError:
                pass
        delay = 1600 if self.generating else 2800
        self._blink_job = self.after(delay, self._blink)

    def _blink(self) -> None:
        self._blink_job = None
        if not self.winfo_exists():
            return
        self._closed = True
        self._draw_all()
        self.after(130, self._open)

    def _open(self) -> None:
        if not self.winfo_exists():
            return
        self._closed = False
        self._draw_all()
        self._schedule_blink()

    def _schedule_look(self) -> None:
        if self._look_job is not None:
            try:
                self.after_cancel(self._look_job)
            except tk.TclError:
                pass
        delay = 700 if self.generating else 1500
        self._look_job = self.after(delay, self._look)

    def _look(self) -> None:
        self._look_job = None
        if not self.winfo_exists() or self._closed:
            self._schedule_look()
            return
        self._pupil = (random.uniform(-4, 4), random.uniform(-3, 3))
        self._draw_all()
        self._schedule_look()


class EyeOverlay:
    """Always-on-top floating Eye on its own Tk thread (survives main window minimize)."""

    def __init__(
        self,
        on_position_save: Callable[[int, int], None] | None = None,
    ) -> None:
        self._on_position_save = on_position_save
        self._cmd: queue.Queue[EyeCommand] = queue.Queue()
        self._thread = threading.Thread(target=self._thread_main, name="raonix-eye", daemon=True)
        self._ready = threading.Event()
        self._shown = False
        self._thread.start()
        self._ready.wait(timeout=5)

    def _thread_main(self) -> None:
        root = tk.Tk()
        root.withdraw()
        self._root = root
        win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.attributes("-alpha", 0.97)
        except tk.TclError:
            pass
        frame = tk.Frame(win, bg="#f3f8ff", highlightbackground="#38bdf8", highlightthickness=2)
        frame.pack()
        canvas = EyeCanvas(frame, style="boy")
        canvas.pack(padx=6, pady=6)
        self._win = win
        self._frame = frame
        self._canvas = canvas
        self._drag: tuple[int, int] | None = None
        self._paint_chrome("boy")

        def press(event):
            self._drag = (event.x_root - win.winfo_x(), event.y_root - win.winfo_y())

        def motion(event):
            if self._drag is None:
                return
            x = event.x_root - self._drag[0]
            y = event.y_root - self._drag[1]
            win.geometry(f"+{int(x)}+{int(y)}")

        def release(_event):
            if self._drag is not None and self._on_position_save:
                self._on_position_save(win.winfo_x(), win.winfo_y())
            self._drag = None

        for widget in (win, frame, canvas):
            widget.bind("<ButtonPress-1>", press)
            widget.bind("<B1-Motion>", motion)
            widget.bind("<ButtonRelease-1>", release)
        self._ready.set()

        def poll():
            try:
                while True:
                    cmd = self._cmd.get_nowait()
                    self._handle(cmd)
            except queue.Empty:
                pass
            if not getattr(self, "_stopping", False):
                root.after(40, poll)
            else:
                root.quit()

        root.after(40, poll)
        root.mainloop()

    def _paint_chrome(self, style: str) -> None:
        canvas = self._canvas
        chrome = canvas.chrome()
        self._frame.configure(bg=chrome["bg"], highlightbackground=chrome["border"])
        self._win.configure(bg=chrome["bg"])
        canvas.configure(bg=chrome["bg"])

    def _handle(self, cmd: EyeCommand) -> None:
        win = getattr(self, "_win", None)
        canvas = getattr(self, "_canvas", None)
        if win is None or canvas is None:
            return
        if cmd.op == "show":
            x, y = cmd.args
            win.geometry(f"+{int(x)}+{int(y)}")
            win.deiconify()
            win.attributes("-topmost", True)
            win.lift()
            self._shown = True
        elif cmd.op == "hide":
            win.withdraw()
            self._shown = False
        elif cmd.op == "style":
            style = str(cmd.args[0])
            canvas.set_style(style)
            self._paint_chrome(style)
            win.update_idletasks()
        elif cmd.op == "generating":
            canvas.set_generating(bool(cmd.args[0]))
        elif cmd.op == "shutdown":
            self._stopping = True
            win.destroy()
            self._root.quit()

    def show(self, x: int, y: int) -> None:
        self._cmd.put(EyeCommand("show", (x, y)))

    def hide(self) -> None:
        self._cmd.put(EyeCommand("hide"))

    def set_style(self, style: str) -> None:
        self._cmd.put(EyeCommand("style", (style,)))

    def set_generating(self, value: bool) -> None:
        self._cmd.put(EyeCommand("generating", (value,)))

    def shutdown(self) -> None:
        self._cmd.put(EyeCommand("shutdown"))
