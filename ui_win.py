"""Small drawing helpers for the Windows window (tkinter canvas): the look of the macOS app, measured from it.
All sizes are given in the Mac app's points; px() scales them to the screen (Windows display scaling)."""
import sys
import tkinter as tk
import tkinter.font as tkfont

# Colors of the dark macOS HUD window
BG = "#29292b"
TILE = "#383839"
PRIMARY, SECONDARY, TERTIARY, QUATERNARY = "#ececec", "#a2a2a5", "#6e6e72", "#525256"
MOOD = {"idle": "#8e8e93", "waiting": "#0a84ff", "bite": "#ff9f0a", "pause": "#bf5af2", "error": "#ff453a"}
GREEN, RED, GRAY, ORANGE = "#2fb851", "#df4138", "#5d5d61", "#d98a00"
# Settings window
S_BG, S_BAR, S_LINE = "#232528", "#27292c", "#3a3c40"
FIELD_BG, FIELD_LINE = "#131416", "#2d2f33"
BTN, BLUE = "#383b3f", "#0a84ff"

_scale = 1.0


def set_scale(root):
    """Display scaling factor (1.0 = 96 dpi)."""
    global _scale
    _scale = max(1.0, root.winfo_fpixels("1i") / 96.0)


def px(v):
    return int(round(v * _scale))


def font(size, weight="regular"):
    fam = "Segoe UI Semibold" if weight == "semibold" else "Segoe UI"
    return (fam, -px(size), "bold" if weight == "bold" else "normal")


def rrect(cv, x1, y1, x2, y2, r, **kw):
    """Rounded rectangle on a canvas."""
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


def dark_titlebar(win):
    """Dark window title bar (Windows 10 20H1+ / 11)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(ctypes.c_int(1)), 4)
    except Exception:
        pass


class CText:
    """Text on a canvas, placed by its baseline (x, baseline in points). anchor: w / e / c. Long text is cut with ..."""
    def __init__(self, cv, x, baseline, text, size, weight="regular", fill=PRIMARY, anchor="w", maxw=None):
        self.cv, self.x, self.base, self.size, self.weight, self.fill, self.anchor, self.maxw = cv, x, baseline, size, weight, fill, anchor, maxw
        self.full = text
        self.item = cv.create_text(0, 0, text="", anchor="n" + {"w": "w", "e": "e", "c": ""}[anchor], fill=fill, font=font(size, weight))
        self._place()

    def _place(self):
        f = tkfont.Font(font=font(self.size, self.weight))
        text = self.full
        if self.maxw and f.measure(text) > px(self.maxw):
            while text and f.measure(text + "\u2026") > px(self.maxw):
                text = text[:-1]
            text += "\u2026"
        self.cv.itemconfig(self.item, text=text, font=font(self.size, self.weight), fill=self.fill)
        self.cv.coords(self.item, px(self.x), px(self.base) - f.metrics("ascent"))

    def config(self, text=None, fg=None, size=None, weight=None):
        if text is not None:
            self.full = text
        if fg is not None:
            self.fill = fg
        if size is not None:
            self.size = size
        if weight is not None:
            self.weight = weight
        self._place()

    def cget(self, what):
        return self.full if what == "text" else None


class RButton(tk.Canvas):
    """Flat rounded button."""
    def __init__(self, parent, w, h, radius, text, bg, fg="#ffffff", size=14, weight="semibold", command=None, parent_bg=BG):
        super().__init__(parent, width=px(w), height=px(h), bg=parent_bg, highlightthickness=0, cursor="hand2")
        self.w, self.h, self.r, self.fg, self.command, self.size, self.weight = px(w), px(h), px(radius), fg, command, size, weight
        self.color, self.disabled = bg, False
        self.shape = rrect(self, 1, 1, self.w - 1, self.h - 1, self.r, fill=bg, outline=bg)
        self.label = self.create_text(self.w / 2, self.h / 2, text=text, fill=fg, font=font(size, weight))
        self.bind("<ButtonRelease-1>", self._click)

    def _click(self, e):
        if not self.disabled and 0 <= e.x <= self.w and 0 <= e.y <= self.h and self.command:
            self.command()

    def config(self, text=None, bg=None, state=None, **_):
        if text is not None:
            self.itemconfig(self.label, text=text)
        if bg is not None:
            self.color = bg
            self.itemconfig(self.shape, fill=bg, outline=bg)
        if state is not None:
            self.disabled = state == "disabled"
            super().config(cursor="arrow" if self.disabled else "hand2")


class FieldBox(tk.Canvas):
    """Rounded, dark text field (right-aligned like the Mac app's)."""
    def __init__(self, parent, var, w=64, h=26, bg=S_BG):
        super().__init__(parent, width=px(w), height=px(h), bg=bg, highlightthickness=0)
        rrect(self, 1, 1, px(w) - 1, px(h) - 1, px(6), fill=FIELD_BG, outline=FIELD_LINE)
        self.entry = tk.Entry(self, textvariable=var, justify="right", bd=0, highlightthickness=0, bg=FIELD_BG, fg=PRIMARY,
                              insertbackground=PRIMARY, font=font(13), selectbackground=BLUE)
        self.create_window(px(w) - px(8), px(h) // 2, window=self.entry, anchor="e", width=px(w) - px(14), height=px(h) - px(8))


class Slider(tk.Canvas):
    """Blue slider 0..100 with a white knob."""
    def __init__(self, parent, var, w=110, command=None, bg=S_BG):
        self.W, self.H, self.var, self.command = px(w), px(20), var, command
        super().__init__(parent, width=self.W, height=self.H, bg=bg, highlightthickness=0, cursor="hand2")
        self.bind("<Button-1>", self._set); self.bind("<B1-Motion>", self._set)
        self.var.trace_add("write", lambda *_: self.draw())
        self.draw()

    def _set(self, e):
        k = px(10)
        v = max(0.0, min(100.0, (e.x - k) / (self.W - 2 * k) * 100))
        self.var.set(round(v))
        if self.command:
            self.command(v)

    def draw(self):
        self.delete("all")
        k, mid = px(10), self.H // 2
        x = k + (self.W - 2 * k) * float(self.var.get()) / 100
        t = max(2, px(2))
        rrect(self, k, mid - t, self.W - k, mid + t, t, fill="#46484c", outline="")
        rrect(self, k, mid - t, max(k + 1, x), mid + t, t, fill=BLUE, outline="")
        self.create_oval(x - k + 1, mid - k + 1, x + k - 1, mid + k - 1, fill="#ffffff", outline="#cfcfcf")


class Switch(tk.Canvas):
    """On/off switch."""
    def __init__(self, parent, var, bg=S_BG):
        self.W, self.H, self.var = px(38), px(22), var
        super().__init__(parent, width=self.W, height=self.H, bg=bg, highlightthickness=0, cursor="hand2")
        self.bind("<Button-1>", lambda e: self.var.set(not self.var.get()))
        self.var.trace_add("write", lambda *_: self.draw())
        self.draw()

    def draw(self):
        self.delete("all")
        on = bool(self.var.get())
        rrect(self, 1, 1, self.W - 1, self.H - 1, self.H // 2, fill=BLUE if on else "#4a4c50", outline="")
        r = self.H // 2 - px(3)
        cx = self.W - self.H // 2 if on else self.H // 2
        self.create_oval(cx - r, self.H // 2 - r, cx + r, self.H // 2 + r, fill="#ffffff", outline="")
