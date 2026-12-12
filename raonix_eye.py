# -*- coding: utf-8 -*-
"""Floating anime Eye companion (Work mode) — draggable desktop overlay."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from dataclasses import dataclass
from typing import Callable

EYE_STYLES = ("boy", "girl")


@dataclass
class EyeCommand:
    op: str
    args: tuple = ()
    kwargs: dict | None = None


class EyeCanvas(tk.Canvas):
    """Two cute anime eyes with blink and gaze animation."""

    def __init__(self, parent, style: str = "boy", width: int = 130, height: int = 58, **kwargs):
        super().__init__(
            parent, width=width, height=height, highlightthickness=0,
            bg="#101012", **kwargs,
        )
        self.style_key = style if style in EYE_STYLES else "boy"
        self.generating = False
        self._blink_job = None
        self._look_job = None
        self._pupil_shift = (0, 0)
        self._draw_all()
        self._schedule_blink()
        self._schedule_look()

    def set_style(self, style: str) -> None:
        if style not in EYE_STYLES:
            return
        self.style_key = style
        self._draw_all()

    def set_generating(self, active: bool) -> None:
        if self.generating == active:
            return
        self.generating = active
        self._draw_all()
        self._schedule_blink()

    def _palette(self) -> dict:
        if self.style_key == "girl":
            return {
                "sclera": "#fff7fb",
                "iris": "#c026d3",
                "iris_dark": "#86198f",
                "pupil": "#1e1b4b",
                "lash": "#4a044e",
                "shine": "#fdf4ff",
                "lid": "#fda4af",
            }
        return {
            "sclera": "#f0f9ff",
            "iris": "#0ea5e9",
            "iris_dark": "#0369a1",
            "pupil": "#0c1222",
            "lash": "#1e3a5f",
            "shine": "#e0f2fe",
            "lid": "#7dd3fc",
        }

    def _draw_all(self) -> None:
        self.delete("all")
        c = self._palette()
        w, h = int(self["width"]), int(self["height"])
        for side, cx in (("l", w * 0.32), ("r", w * 0.68)):
            self._draw_eye(side, cx, h * 0.52, c)
        if self.generating:
            self.create_text(w / 2, h - 6, text="…", fill=c["iris"], font=("TkDefaultFont", 8, "bold"))

    def _draw_eye(self, side: str, cx: float, cy: float, c: dict) -> None:
        girl = self.style_key == "girl"
        rw = 26 if girl else 22
        rh = 30 if girl else 24
        sx, sy = self._pupil_shift
        # sclera (anime almond)
        self.create_oval(cx - rw, cy - rh, cx + rw, cy + rh * 0.92, fill=c["sclera"], outline=c["lash"], width=1)
        # upper lid line
        self.create_arc(
            cx - rw - 2, cy - rh - 4, cx + rw + 2, cy + rh * 0.5,
            start=15 if side == "l" else 165, extent=150, style="arc",
            width=2 if girl else 1, outline=c["lash"],
        )
        # iris
        ir = 11 if girl else 9
        self.create_oval(cx - ir + sx, cy - ir + sy, cx + ir + sx, cy + ir + sy, fill=c["iris"], outline=c["iris_dark"])
        # pupil
        pr = 5 if girl else 4
        self.create_oval(cx - pr + sx, cy - pr + sy, cx + pr + sx, cy + pr + sy, fill=c["pupil"], outline="")
        # shines
        self.create_oval(cx - 6 + sx, cy - 8 + sy, cx - 2 + sx, cy - 4 + sy, fill=c["shine"], outline="")
        if girl:
            self.create_oval(cx + 2 + sx, cy - 2 + sy, cx + 5 + sx, cy + 1 + sy, fill=c["shine"], outline="")
            # lashes
            for i, dx in enumerate((-12, -6, 0, 6, 12)):
                self.create_line(
                    cx + dx, cy - rh - 2, cx + dx * 1.1, cy - rh - 10 - (i % 2),
                    fill=c["lash"], width=2,
                )
        else:
            self.create_line(cx - rw, cy - rh + 2, cx + rw, cy - rh + 2, fill=c["lid"], width=2)

    def _schedule_blink(self) -> None:
        if self._blink_job is not None:
            self.after_cancel(self._blink_job)
        delay = 1800 if self.generating else 2600
        self._blink_job = self.after(delay, self._blink)

    def _blink(self) -> None:
        self._blink_job = None
        if not self.winfo_exists():
            return
        c = self._palette()
        w, h = int(self["width"]), int(self["height"])
        for cx in (w * 0.32, w * 0.68):
            self.create_line(cx - 20, h * 0.5, cx + 20, h * 0.5, fill=c["lash"], width=3, tags="blink")
        self.after(120, self._unblink)

    def _unblink(self) -> None:
        self.delete("blink")
        self._schedule_blink()

    def _schedule_look(self) -> None:
        if self._look_job is not None:
            self.after_cancel(self._look_job)
        delay = 700 if self.generating else 1400
        self._look_job = self.after(delay, self._look)

    def _look(self) -> None:
        self._look_job = None
        if not self.winfo_exists():
            return
        import random
        self._pupil_shift = (random.uniform(-3, 3), random.uniform(-2, 2))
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
            win.attributes("-alpha", 0.94)
        except tk.TclError:
            pass
        win.configure(bg="#101012")
        frame = tk.Frame(win, bg="#101012", highlightbackground="#2dd4bf", highlightthickness=1)
        frame.pack()
        canvas = EyeCanvas(frame, style="boy")
        canvas.pack(padx=4, pady=4)
        self._win = win
        self._canvas = canvas
        self._drag: tuple[int, int] | None = None

        def press(event):
            self._drag = (event.x_root - win.winfo_x(), event.y_root - win.winfo_y())

        def motion(event):
            if self._drag is None:
                return
            x = event.x_root - self._drag[0]
            y = event.y_root - self._drag[1]
            win.geometry(f"+{x}+{y}")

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

    def _handle(self, cmd: EyeCommand) -> None:
        win = getattr(self, "_win", None)
        canvas = getattr(self, "_canvas", None)
        if win is None:
            return
        if cmd.op == "show":
            x, y = cmd.args
            win.geometry(f"+{int(x)}+{int(y)}")
            win.deiconify()
            win.attributes("-topmost", True)
            self._shown = True
        elif cmd.op == "hide":
            win.withdraw()
            self._shown = False
        elif cmd.op == "style" and canvas:
            canvas.set_style(str(cmd.args[0]))
        elif cmd.op == "generating" and canvas:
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