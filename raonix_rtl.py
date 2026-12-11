# -*- coding: utf-8 -*-
"""Small, dependency-free Arabic/Persian shaping and bidi helpers.

Tk 8.6 does not shape Arabic script or apply the Unicode bidi algorithm, so
Persian text appears with disconnected letters and reversed words. This module
turns logical text into a visual string that Tk can render correctly, while
keeping a logical <-> visual index map for cursor and selection handling.

It uses the system FriBidi library through ctypes when available (it is a
dependency of Pango on most Linux desktops) and falls back to a compact
approximation otherwise. Shaping is a standard Arabic joining implementation.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import unicodedata

# base letter -> (isolated, final, initial, medial); None means the form does
# not exist. Presentation Forms-B.
FORMS: dict[str, tuple[str, str | None, str | None, str | None]] = {
    "\u0621": ("\ufe80", None, None, None),          # hamza
    "\u0622": ("\ufe81", "\ufe82", None, None),      # alef madda
    "\u0623": ("\ufe83", "\ufe84", None, None),      # alef hamza above
    "\u0624": ("\ufe85", "\ufe86", None, None),      # waw hamza
    "\u0625": ("\ufe87", "\ufe88", None, None),      # alef hamza below
    "\u0626": ("\ufe89", "\ufe8a", "\ufe8b", "\ufe8c"),
    "\u0627": ("\ufe8d", "\ufe8e", None, None),      # alef
    "\u0628": ("\ufe8f", "\ufe90", "\ufe91", "\ufe92"),
    "\u0629": ("\ufe93", "\ufe94", None, None),      # teh marbuta
    "\u062a": ("\ufe95", "\ufe96", "\ufe97", "\ufe98"),
    "\u062b": ("\ufe99", "\ufe9a", "\ufe9b", "\ufe9c"),
    "\u062c": ("\ufe9d", "\ufe9e", "\ufe9f", "\ufea0"),
    "\u062d": ("\ufea1", "\ufea2", "\ufea3", "\ufea4"),
    "\u062e": ("\ufea5", "\ufea6", "\ufea7", "\ufea8"),
    "\u062f": ("\ufea9", "\ufeaa", None, None),
    "\u0630": ("\ufeab", "\ufeac", None, None),
    "\u0631": ("\ufead", "\ufeae", None, None),
    "\u0632": ("\ufeaf", "\ufeb0", None, None),
    "\u0633": ("\ufeb1", "\ufeb2", "\ufeb3", "\ufeb4"),
    "\u0634": ("\ufeb5", "\ufeb6", "\ufeb7", "\ufeb8"),
    "\u0635": ("\ufeb9", "\ufeba", "\ufebb", "\ufebc"),
    "\u0636": ("\ufebd", "\ufebe", "\ufebf", "\ufec0"),
    "\u0637": ("\ufec1", "\ufec2", "\ufec3", "\ufec4"),
    "\u0638": ("\ufec5", "\ufec6", "\ufec7", "\ufec8"),
    "\u0639": ("\ufec9", "\ufeca", "\ufecb", "\ufecc"),
    "\u063a": ("\ufecd", "\ufece", "\ufecf", "\ufed0"),
    "\u0640": ("\u0640", "\u0640", "\u0640", "\u0640"),  # tatweel
    "\u0641": ("\ufed1", "\ufed2", "\ufed3", "\ufed4"),
    "\u0642": ("\ufed5", "\ufed6", "\ufed7", "\ufed8"),
    "\u0643": ("\ufed9", "\ufeda", "\ufedb", "\ufedc"),
    "\u0644": ("\ufedd", "\ufede", "\ufedf", "\ufee0"),
    "\u0645": ("\ufee1", "\ufee2", "\ufee3", "\ufee4"),
    "\u0646": ("\ufee5", "\ufee6", "\ufee7", "\ufee8"),
    "\u0647": ("\ufee9", "\ufeea", "\ufeeb", "\ufeec"),
    "\u0648": ("\ufeed", "\ufeee", None, None),
    "\u0649": ("\ufeef", "\ufef0", None, None),
    "\u064a": ("\ufef1", "\ufef2", "\ufef3", "\ufef4"),
    "\u0671": ("\ufb50", "\ufb51", None, None),      # alef wasla
    "\u067e": ("\ufb56", "\ufb57", "\ufb58", "\ufb59"),  # peh
    "\u0686": ("\ufb7a", "\ufb7b", "\ufb7c", "\ufb7d"),  # tcheh
    "\u0698": ("\ufb8a", "\ufb8b", None, None),      # jeh
    "\u06a9": ("\ufb8e", "\ufb8f", "\ufb90", "\ufb91"),  # keheh
    "\u06af": ("\ufb92", "\ufb93", "\ufb94", "\ufb95"),  # gaf
    "\u06cc": ("\ufbfc", "\ufbfd", "\ufbfe", "\ufbff"),  # farsi yeh
    "\u06c1": ("\ufba6", "\ufba7", "\ufba8", "\ufba9"),  # heh goal
    "\u06d5": ("\ufbaa", "\ufbab", "\ufbac", "\ufbad"),  # ae
}

ZWNJ = "\u200c"
ZWJ = "\u200d"


def _is_diacritic(ch: str) -> bool:
    return (
        "\u064b" <= ch <= "\u065f"
        or ch == "\u0670"
        or "\u06d6" <= ch <= "\u06ed"
    )


def _joins_left(ch: str) -> bool:
    info = FORMS.get(ch)
    return bool(info and (info[2] or info[3]))


def _joins_right(ch: str) -> bool:
    info = FORMS.get(ch)
    return bool(info and (info[1] or info[3]))


def shape_arabic(text: str) -> str:
    """Replace Arabic/Persian letters with contextual presentation forms."""
    chars = list(text)
    out: list[str] = []
    for index, ch in enumerate(chars):
        info = FORMS.get(ch)
        if info is None:
            out.append(ch)
            continue

        # Find the previous/next meaningful neighbour, skipping diacritics.
        prev_join = False
        cursor = index - 1
        while cursor >= 0 and _is_diacritic(chars[cursor]):
            cursor -= 1
        if cursor >= 0:
            prev = chars[cursor]
            if prev == ZWJ:
                prev_join = True
            elif prev == ZWNJ:
                prev_join = False
            else:
                prev_join = _joins_left(prev)

        next_join = False
        cursor = index + 1
        while cursor < len(chars) and _is_diacritic(chars[cursor]):
            cursor += 1
        if cursor < len(chars):
            nxt = chars[cursor]
            if nxt == ZWJ:
                next_join = True
            elif nxt == ZWNJ:
                next_join = False
            else:
                next_join = _joins_right(nxt)

        isolated, final, initial, medial = info
        if prev_join and next_join and medial:
            out.append(medial)
        elif prev_join and final:
            out.append(final)
        elif next_join and initial:
            out.append(initial)
        else:
            out.append(isolated)
    return "".join(out)


# ---------------------------------------------------------------- bidi ----

_fribidi = None
_fribidi_checked = False


def _load_fribidi():
    global _fribidi, _fribidi_checked
    if _fribidi_checked:
        return _fribidi
    _fribidi_checked = True
    try:
        name = ctypes.util.find_library("fribidi") or "libfribidi.so.0"
        lib = ctypes.CDLL(name)
        lib.fribidi_log2vis.argtypes = [
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_int32,
            ctypes.POINTER(ctypes.c_int32),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_int32),
            ctypes.POINTER(ctypes.c_int32),
            ctypes.POINTER(ctypes.c_int8),
        ]
        lib.fribidi_log2vis.restype = ctypes.c_int8
        _fribidi = lib
    except (OSError, AttributeError):
        _fribidi = None
    return _fribidi


def _bidi_line(line: str) -> tuple[str, list[int], list[int]]:
    """Return visual line plus logical->visual and visual->logical maps."""
    length = len(line)
    if length == 0:
        return "", [], []
    lib = _load_fribidi()
    if lib is not None:
        arr = (ctypes.c_uint32 * length)(*[ord(ch) for ch in line])
        visual = (ctypes.c_uint32 * length)()
        l2v = (ctypes.c_int32 * length)()
        v2l = (ctypes.c_int32 * length)()
        levels = (ctypes.c_int8 * length)()
        base = ctypes.c_int32(2)  # FRIBIDI_PAR_ON: auto-detect
        ok = lib.fribidi_log2vis(
            arr, length, ctypes.byref(base), visual, l2v, v2l, levels
        )
        if ok:
            return (
                "".join(chr(visual[i]) for i in range(length)),
                list(l2v),
                list(v2l),
            )
    return _bidi_fallback(line)


def _bidi_fallback(line: str) -> tuple[str, list[int], list[int]]:
    """Compact approximation used only when libfribidi is unavailable."""
    classes: list[str] = []
    for ch in line:
        bidi = unicodedata.bidirectional(ch)
        if bidi in ("R", "AL"):
            classes.append("R")
        elif bidi == "L":
            classes.append("L")
        else:
            classes.append("N")
    first = next((c for c in classes if c in ("R", "L")), "L")
    base_rtl = first == "R"
    runs: list[tuple[str, int, int]] = []
    start = 0
    for i in range(1, len(line) + 1):
        if i == len(line) or classes[i] != classes[start]:
            cls = classes[start]
            if cls == "N":
                cls = "R" if base_rtl else "L"
            if runs and runs[-1][0] == cls:
                runs[-1] = (cls, runs[-1][1], i)
            else:
                runs.append((cls, start, i))
            start = i
    order = list(range(len(runs)))
    if base_rtl:
        order.reverse()
    visual_chars: list[str] = []
    v2l: list[int] = []
    for run_index in order:
        cls, a, b = runs[run_index]
        indices = list(range(a, b))
        if cls == "R":
            indices.reverse()
        for idx in indices:
            visual_chars.append(line[idx])
            v2l.append(idx)
    l2v = [0] * len(line)
    for v, l in enumerate(v2l):
        l2v[l] = v
    return "".join(visual_chars), l2v, v2l


def to_visual(text: str) -> tuple[str, list[int], list[int]]:
    """Shape and reorder *text* for display in an LTR Tk widget.

    Returns ``(visual, logical_to_visual, visual_to_logical)``. Both maps cover
    every character, including newlines, so cursor positions can be translated.
    """
    shaped = shape_arabic(text)
    lines = shaped.split("\n")
    visual_lines: list[str] = []
    l2v: list[int] = []
    v2l: list[int] = []
    l_offset = 0
    v_offset = 0
    for line_index, line in enumerate(lines):
        vis, line_l2v, line_v2l = _bidi_line(line)
        visual_lines.append(vis)
        l2v.extend(v_offset + pos for pos in line_l2v)
        v2l.extend(l_offset + pos for pos in line_v2l)
        l_offset += len(line)
        v_offset += len(vis)
        if line_index != len(lines) - 1:
            # Newline maps to the newline in both orders.
            l2v.append(v_offset)
            v2l.append(l_offset)
            l_offset += 1
            v_offset += 1
    return "\n".join(visual_lines), l2v, v2l


def is_rtl(text: str) -> bool:
    """True when the first strong character in *text* is right-to-left."""
    for ch in text:
        bidi = unicodedata.bidirectional(ch)
        if bidi in ("R", "AL"):
            return True
        if bidi == "L":
            return False
    return False


def visual_to_logical(text: str, visual_index: int) -> int:
    """Translate a visual cursor offset back to a logical offset."""
    if not text:
        return 0
    _, _, v2l = to_visual(text)
    rtl = is_rtl(text)
    if visual_index <= 0:
        return len(text) if rtl else 0
    if visual_index >= len(v2l):
        return 0 if rtl else len(text)
    return max(v2l[visual_index - 1], v2l[visual_index])


def logical_to_visual(text: str, logical_index: int) -> int:
    """Translate a logical cursor offset to a visual offset."""
    if not text:
        return 0
    _, l2v, v2l = to_visual(text)
    rtl = is_rtl(text)
    if logical_index <= 0:
        return len(v2l) if rtl else 0
    if logical_index >= len(text):
        return 0 if rtl else len(v2l)
    return max(l2v[logical_index - 1], l2v[logical_index])


# --------------------------------------------------------------- input ----

class RTLInput:
    """A logical-text editor for a Tk Text widget.

    The widget shows shaped, bidi-ordered text; the class keeps the original
    logical string so what is sent to the model is always correct. It supports
    typing, selection, copy/cut/paste, undo/redo and the usual movement keys.
    """

    MAX_UNDO = 120

    def __init__(self, widget, on_submit, placeholder: str = "") -> None:
        self.widget = widget
        self.on_submit = on_submit
        self.placeholder = placeholder
        self._placeholder_active = False
        self.logical = ""
        self.cursor = 0
        self.anchor: int | None = None
        self._l2v: list[int] = []
        self._v2l: list[int] = []
        self._undo: list[tuple[str, int, int | None]] = []
        self._redo: list[tuple[str, int, int | None]] = []
        self._rendering = False

        widget.bind("<KeyPress>", self._on_key)
        widget.bind("<ButtonRelease-1>", self._on_click, add="+")
        widget.bind("<Button-2>", self._on_middle_paste)
        widget.bind("<Control-a>", self._select_all)
        widget.bind("<Control-A>", self._select_all)
        try:
            widget.tag_configure("rtl", justify="right", rmargin=10)
        except Exception:
            pass
        try:
            widget.tag_configure("placeholder", foreground="#64748b")
        except Exception:
            pass
        self._render()

    # ---------------------------------------------------------- public ----

    def get(self) -> str:
        return self.logical

    def set_text(self, text: str) -> None:
        self.logical = text
        self.cursor = len(text)
        self.anchor = None
        self._undo.clear()
        self._redo.clear()
        self._render()

    def clear(self) -> None:
        self.logical = ""
        self.cursor = 0
        self.anchor = None
        self._render()

    def focus_set(self) -> None:
        self.widget.focus_set()

    # Public clipboard/edit actions (used by the Edit menu).
    def copy(self) -> bool:
        if self._placeholder_active:
            return False
        return self._copy_selection()

    def cut(self) -> bool:
        if self._placeholder_active:
            return False
        return self._cut_selection()

    def paste(self) -> bool:
        try:
            text = self.widget.clipboard_get()
        except Exception:
            return False
        self._insert(text)
        return True

    def undo(self) -> None:
        self._undo_edit()

    def redo(self) -> None:
        self._redo_edit()

    def select_all(self) -> None:
        self._select_all()

    # -------------------------------------------------------- rendering ----

    def _render(self) -> None:
        visual, l2v, v2l = to_visual(self.logical)
        self._l2v, self._v2l = l2v, v2l
        self._placeholder_active = bool(self.placeholder) and not self.logical
        display = self.placeholder if self._placeholder_active else visual
        self._rendering = True
        try:
            self.widget.configure(state="normal")
            self.widget.delete("1.0", "end")
            if display:
                self.widget.insert("1.0", display)
                if self._placeholder_active:
                    self.widget.tag_add("placeholder", "1.0", "end")
            cursor_visual = self._to_visual(self.cursor)
            self.widget.mark_set("insert", self._index(cursor_visual, display))
            self.widget.tag_remove("sel", "1.0", "end")
            self.widget.tag_remove("rtl", "1.0", "end")
            if is_rtl(self.logical):
                self.widget.tag_add("rtl", "1.0", "end")
            if self.anchor is not None and self.anchor != self.cursor:
                a, b = sorted((self.anchor, self.cursor))
                indices = [self._l2v[i] for i in range(a, b) if i < len(self._l2v)]
                if indices:
                    va, vb = min(indices), max(indices) + 1
                    self.widget.tag_add(
                        "sel", self._index(va, visual), self._index(vb, visual)
                    )
            self.widget.see("insert")
        finally:
            self._rendering = False

    @staticmethod
    def _index(offset: int, visual: str) -> str:
        offset = max(0, min(offset, len(visual)))
        line = visual.count("\n", 0, offset) + 1
        last = visual.rfind("\n", 0, offset)
        column = offset - (last + 1)
        return f"{line}.{column}"

    def _offset(self, index: str) -> int:
        return len(self.widget.get("1.0", index))

    def _to_visual(self, logical: int) -> int:
        if not self._l2v:
            return 0
        rtl = is_rtl(self.logical)
        if logical <= 0:
            return len(self._v2l) if rtl else 0
        if logical >= len(self.logical):
            return 0 if rtl else len(self._v2l)
        return max(self._l2v[logical - 1], self._l2v[logical])

    def _to_logical(self, visual: int) -> int:
        if not self._v2l:
            return 0
        rtl = is_rtl(self.logical)
        if visual <= 0:
            return len(self.logical) if rtl else 0
        if visual >= len(self._v2l):
            return 0 if rtl else len(self.logical)
        return max(self._v2l[visual - 1], self._v2l[visual])

    # -------------------------------------------------------- selection ----

    def _selection(self) -> tuple[int, int] | None:
        try:
            start = self.widget.index("sel.first")
            end = self.widget.index("sel.last")
        except Exception:
            return None
        va, vb = self._offset(start), self._offset(end)
        if va >= vb:
            return None
        logical = [
            self._v2l[i] for i in range(va, vb) if i < len(self._v2l)
        ]
        if not logical:
            return None
        return min(logical), max(logical) + 1

    def _copy_selection(self) -> bool:
        selection = self._selection()
        if not selection:
            return False
        a, b = selection
        self.widget.clipboard_clear()
        self.widget.clipboard_append(self.logical[a:b])
        return True

    def _cut_selection(self) -> bool:
        selection = self._selection()
        if not selection:
            return False
        a, b = selection
        self._push_undo()
        self.widget.clipboard_clear()
        self.widget.clipboard_append(self.logical[a:b])
        self.logical = self.logical[:a] + self.logical[b:]
        self.cursor = a
        self.anchor = None
        self._render()
        return True

    # ------------------------------------------------------------- edits ----

    def _push_undo(self) -> None:
        self._undo.append((self.logical, self.cursor, self.anchor))
        if len(self._undo) > self.MAX_UNDO:
            self._undo.pop(0)
        self._redo.clear()

    def _replace_selection(self, text: str) -> None:
        selection = self._selection()
        if selection:
            a, b = selection
            self.logical = self.logical[:a] + self.logical[b:]
            self.cursor = a
            self.anchor = None
        self.logical = (
            self.logical[: self.cursor] + text + self.logical[self.cursor :]
        )
        self.cursor += len(text)
        self.anchor = None

    def _insert(self, text: str) -> None:
        if not text:
            return
        self._push_undo()
        self._replace_selection(text)
        self._render()

    def _delete_back(self) -> None:
        selection = self._selection()
        if selection:
            a, b = selection
            self._push_undo()
            self.logical = self.logical[:a] + self.logical[b:]
            self.cursor = a
            self.anchor = None
            self._render()
            return
        if self.cursor <= 0:
            return
        self._push_undo()
        self.logical = self.logical[: self.cursor - 1] + self.logical[self.cursor :]
        self.cursor -= 1
        self.anchor = None
        self._render()

    def _delete_forward(self) -> None:
        selection = self._selection()
        if selection:
            a, b = selection
            self._push_undo()
            self.logical = self.logical[:a] + self.logical[b:]
            self.cursor = a
            self.anchor = None
            self._render()
            return
        if self.cursor >= len(self.logical):
            return
        self._push_undo()
        self.logical = self.logical[: self.cursor] + self.logical[self.cursor + 1 :]
        self.anchor = None
        self._render()

    def _undo_edit(self) -> None:
        if not self._undo:
            return
        self._redo.append((self.logical, self.cursor, self.anchor))
        self.logical, self.cursor, self.anchor = self._undo.pop()
        self._render()

    def _redo_edit(self) -> None:
        if not self._redo:
            return
        self._undo.append((self.logical, self.cursor, self.anchor))
        self.logical, self.cursor, self.anchor = self._redo.pop()
        self._render()

    # ---------------------------------------------------------- movement ----

    def _move(self, delta: int, extend: bool) -> None:
        visual = self._to_visual(self.cursor) + delta
        visual = max(0, min(visual, len(self._v2l)))
        target = self._to_logical(visual)
        if extend:
            if self.anchor is None:
                self.anchor = self.cursor
        else:
            self.anchor = None
        self.cursor = target
        self._render()

    def _line_start(self) -> int:
        return self._offset(self.widget.index("insert linestart"))

    def _line_end(self) -> int:
        return self._offset(self.widget.index("insert lineend"))

    def _home(self, extend: bool) -> None:
        target = self._to_logical(self._line_start())
        if extend:
            if self.anchor is None:
                self.anchor = self.cursor
        else:
            self.anchor = None
        self.cursor = target
        self._render()

    def _end(self, extend: bool) -> None:
        target = self._to_logical(self._line_end())
        if extend:
            if self.anchor is None:
                self.anchor = self.cursor
        else:
            self.anchor = None
        self.cursor = target
        self._render()

    def _vertical(self, direction: int, extend: bool) -> None:
        line = int(self.widget.index("insert").split(".")[0])
        target_line = max(1, line + direction)
        if target_line == line:
            return
        offset = self._offset(f"{target_line}.0")
        target = self._to_logical(offset)
        if extend:
            if self.anchor is None:
                self.anchor = self.cursor
        else:
            self.anchor = None
        self.cursor = target
        self._render()

    # ------------------------------------------------------------ events ----

    def _select_all(self, _event=None):
        self.anchor = 0
        self.cursor = len(self.logical)
        self._render()
        return "break"

    def _on_key(self, event):
        if self._rendering:
            return None
        control = bool(event.state & 0x4)
        shift = bool(event.state & 0x1)
        key = event.keysym
        lower = key.lower()

        if control:
            if lower == "a":
                return self._select_all()
            if lower == "c":
                self._copy_selection()
                return "break"
            if lower == "x":
                self._cut_selection()
                return "break"
            if lower == "v":
                try:
                    text = self.widget.clipboard_get()
                except Exception:
                    text = ""
                self._insert(text)
                return "break"
            if lower == "z":
                self._undo_edit()
                return "break"
            if lower == "y":
                self._redo_edit()
                return "break"
            if key == "BackSpace":
                # Delete the previous word.
                if self.cursor > 0:
                    self._push_undo()
                    index = self.cursor
                    while index > 0 and self.logical[index - 1].isspace():
                        index -= 1
                    while index > 0 and not self.logical[index - 1].isspace():
                        index -= 1
                    self.logical = self.logical[:index] + self.logical[self.cursor :]
                    self.cursor = index
                    self.anchor = None
                    self._render()
                return "break"
            if key in ("Left", "Right"):
                # Move by word. In RTL text, visual left is logical forward.
                visual_left = key == "Left"
                step = -1 if visual_left != is_rtl(self.logical) else 1
                index = self.cursor
                if step < 0:
                    while index > 0 and self.logical[index - 1].isspace():
                        index -= 1
                    while index > 0 and not self.logical[index - 1].isspace():
                        index -= 1
                else:
                    while index < len(self.logical) and not self.logical[index].isspace():
                        index += 1
                    while index < len(self.logical) and self.logical[index].isspace():
                        index += 1
                if shift:
                    if self.anchor is None:
                        self.anchor = self.cursor
                else:
                    self.anchor = None
                self.cursor = index
                self._render()
                return "break"
            return "break"

        if key in ("Return", "KP_Enter"):
            if shift:
                self._insert("\n")
            else:
                self.on_submit()
            return "break"
        if key == "BackSpace":
            self._delete_back()
            return "break"
        if key == "Delete":
            self._delete_forward()
            return "break"
        if key == "Left":
            self._move(-1, shift)
            return "break"
        if key == "Right":
            self._move(1, shift)
            return "break"
        if key == "Up":
            self._vertical(-1, shift)
            return "break"
        if key == "Down":
            self._vertical(1, shift)
            return "break"
        if key == "Home":
            self._home(shift)
            return "break"
        if key == "End":
            self._end(shift)
            return "break"
        if key == "Tab":
            self._insert("    ")
            return "break"
        if key == "Escape":
            return None
        if event.char and event.char.isprintable():
            self._insert(event.char)
            return "break"
        return "break"

    def _on_click(self, _event=None):
        selection = self._selection()
        if selection:
            self.anchor, self.cursor = selection
            # Keep the widget's own selection; it matches the visual range.
            return None
        try:
            visual = self._offset(self.widget.index("insert"))
        except Exception:
            return None
        self.cursor = self._to_logical(visual)
        self.anchor = None
        return None

    def _on_middle_paste(self, _event=None):
        """Paste the X11 primary selection through the logical model."""
        try:
            text = self.widget.clipboard_get(selection="PRIMARY")
        except Exception:
            return "break"
        self._insert(text)
        return "break"
