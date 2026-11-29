"""Mini window for Windows (tkinter, ships with Python): start/stop for fish.py, shows status and counters.
The counterpart of FishingPanel.swift; it reads the same output lines of fish.py and edits the same settings.json.
Start it with start_win.bat (no console window) or:  .venv\\Scripts\\pythonw.exe panel_win.py"""
import json, math, os, queue, subprocess, sys, threading, time
import tkinter as tk
import ui_win as ui
from ui_win import px

HERE = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
SETTINGS = os.path.join(HERE, "settings.json")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

NO_WINDOW_FLAG = NO_WINDOW

# Sections of the settings window; keys match fish.py (SETTING_KEYS), the defaults come from `fish.py --defaults`.
# kinds: float, int, bool, range, rangeint, slider
SECTIONS = [
    ("Timing", [
        ("REACT_DELAY", "Reaction time", "After a bite. The check time of about 1.2 s counts towards it", "range", "s", 0),
        ("LOOT_WAIT", "Loot wait", "Wait after reeling in until the loot is done", "range", "s", 0),
        ("RECAST_PAUSE", "Pause before next cast", "Random pause between looting and the next cast", "range", "s", 0),
        ("BITE_TIMEOUT", "Bite timeout", "No bite within this time: cast again", "float", "s", 1),
        ("RANDOM_PAUSE_EVERY", "Extra pause every", "Extra pause after a random number of catches in this range", "rangeint", "catches", 1),
        ("RANDOM_PAUSE_SECONDS", "Extra pause length", "Length of the extra pause", "range", "s", 0),
    ]),
    ("Audio", [
        ("MIN_LOUDNESS", "Minimum loudness", "A sound must be at least this loud (0 to 100) to count as a bite. Lower also catches quieter bites, "
         "but may react to other players' bites. After a timeout the main window shows how loud the loudest sound was. "
         "Applies from the next cast", "slider", "", 0),
    ]),
    ("Safety", [
        ("MAX_TIMEOUTS", "Max timeouts in a row", "Then the run stops", "int", "", 1),
        ("MAX_IGNORED", "Max ignored sounds in a row", "Too quiet / too short / wrong sound, then the run stops", "int", "", 1),
        ("NO_AUDIO_TIMEOUT", "No-audio timeout", "No audio from WoW for this long: the run stops", "float", "s", 1),
        ("ENV_CHECK_EVERY", "WoW check interval", "How often to check that WoW runs and is visible", "float", "s", 0.5),
        ("NOT_VISIBLE_LIMIT", "Max \"not visible\" checks", "In a row, then the run stops", "int", "", 1),
    ]),
    ("Debug", [
        ("LOG_FILE", "Write log file", "Saves the output of every run to fish.log in the project folder", "bool", "", 0),
        ("DEBUG_SAMPLES", "Record samples", "Records the whole run and every bite candidate into samples_run/", "bool", "", 0),
    ]),
]


def read_settings():
    try:
        with open(SETTINGS) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def write_settings(d):
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=2, sort_keys=True)
    os.replace(tmp, SETTINGS)


def key_name(vk):
    if sys.platform == "win32":
        import platform_win
        return platform_win.key_name(vk)
    return f"Key {vk}"


class Panel:
    def __init__(self):
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass
        self.root = r = tk.Tk()
        r.title("Forever Fishing")
        r.configure(bg=ui.BG)
        r.resizable(False, False)
        ui.set_scale(r)
        r.geometry(f"{px(280)}x{px(296)}")
        ui.dark_titlebar(r)
        r.protocol("WM_DELETE_WINDOW", self.quit)
        self.proc = None
        self.out = queue.Queue()
        self.catches = self.timeouts = 0
        self.start_time = None
        self.accumulated = 0.0
        self.pause_until = None
        self.mood = "idle"
        self.sounds_ready = False
        self.sounds_proc = None
        self.user_stopped = self.stop_notified = False
        self.capturing = False
        self.settings_win = None
        self.base_hint = "Do not minimize WoW"
        self.build()
        self.set_mood("idle", "Stopped")
        self.show_key()
        r.after(100, self.poll)
        r.after(1000, self.tick)
        self.check_sounds()

    # ---- layout (measured from the Mac app; coordinates in its points, the title bar is the native one) -------------
    def build(self):
        r = self.root
        cv = self.cv = tk.Canvas(r, width=px(280), height=px(296), bg=ui.BG, highlightthickness=0)
        cv.pack()
        self.dot_item = cv.create_oval(px(18), px(16), px(28), px(26), fill=ui.MOOD["idle"], width=0)
        self.status = ui.CText(cv, 36, 26, "", 13, "regular", ui.SECONDARY, "w", maxw=162)
        self.reset_btn = self.icon(cv, 222, "\u21ba", "Segoe UI Symbol", 17, self.reset_counters)
        self.gear_btn = self.icon(cv, 250, "\ue713", "Segoe MDL2 Assets", 14, self.open_settings)

        self.big = ui.CText(cv, 16, 91.5, "0", 60, "bold", ui.PRIMARY, "w")
        ui.CText(cv, 18, 109.5, "CATCHES", 10, "semibold", ui.TERTIARY, "w")
        self.key_label = ui.CText(cv, 262, 91.5, "#", 60, "bold", ui.PRIMARY, "e")
        cv.tag_bind(self.key_label.item, "<Double-Button-1>", lambda e: self.start_capture())
        self.key_caption = ui.CText(cv, 262, 109.5, "FISHING-KEY", 9.5, "semibold", ui.TERTIARY, "e")

        for x1, x2, cap, name in ((18, 122, "TIMEOUTS", "timeout_val"), (132, 262, "RUNTIME", "time_val")):
            ui.rrect(cv, px(x1), px(126), px(x2), px(180), px(12), fill=ui.TILE, outline="")
            ui.CText(cv, x1 + 12, 145, cap, 9.5, "semibold", ui.TERTIARY, "w")
            setattr(self, name, ui.CText(cv, x1 + 12, 166.5, "0" if name == "timeout_val" else "00:00:00", 17, "semibold", ui.PRIMARY, "w"))

        self.last_bite = ui.CText(cv, 140, 203, "No bite yet", 11, "regular", ui.TERTIARY, "c", maxw=244)
        self.button = ui.RButton(cv, 244, 40, 12, "Start", ui.GREEN, command=self.toggle)
        cv.create_window(px(18), px(216), anchor="nw", window=self.button)
        self.hint = ui.CText(cv, 140, 276, self.base_hint, 10, "regular", ui.QUATERNARY, "c", maxw=244)
        r.bind("<Button-1>", self.on_click, add="+")

    def icon(self, cv, cx, glyph, family, size, command):
        """Small symbol button (reset / settings), 24 x 24 points around (cx, 21)."""
        box = cv.create_rectangle(px(cx - 12), px(9), px(cx + 12), px(33), fill=ui.BG, outline="")
        txt = cv.create_text(px(cx), px(21), text=glyph, fill=ui.SECONDARY, font=(family, -px(size)))
        for item in (box, txt):
            cv.tag_bind(item, "<Button-1>", lambda e: command())
            cv.tag_bind(item, "<Enter>", lambda e, t=txt: (cv.itemconfig(t, fill=ui.PRIMARY), cv.config(cursor="hand2")))
            cv.tag_bind(item, "<Leave>", lambda e, t=txt: (cv.itemconfig(t, fill=ui.SECONDARY), cv.config(cursor="")))
        return txt

    # ---- state ------------------------------------------------------------------------------------------------
    def set_mood(self, mood, text):
        self.mood = mood
        self.cv.itemconfig(self.dot_item, fill=ui.MOOD[mood])
        self.status.config(text=text, fg=ui.SECONDARY if mood == "idle" else ui.PRIMARY)

    def style_button(self, running=False, title=None, color=None):
        self.button.config(text=title or ("Stop" if running else "Start"), bg=color or (ui.RED if running else ui.GREEN))

    def set_hint(self, text):
        self.base_hint = text
        self.hint.config(text=text)

    def flash_hint(self, text):
        self.hint.config(text=text)
        self.root.after(5000, lambda: self.hint.config(text=self.base_hint))

    def update_counters(self):
        self.big.config(text=str(self.catches))
        self.timeout_val.config(text=str(self.timeouts))

    def reset_counters(self):
        self.catches = self.timeouts = 0
        self.accumulated = 0.0
        self.start_time = time.time() if self.proc else None
        self.last_bite.config(text="No bite yet")
        self.time_val.config(text="00:00:00")
        self.update_counters()

    # ---- fishing key ------------------------------------------------------------------------------------------
    def current_key(self):
        v = read_settings().get("KEYCODE_WIN")
        return v if isinstance(v, int) and not isinstance(v, bool) else 0xBF

    def show_key(self):
        name = key_name(self.current_key())
        self.key_label.config(text=name, size=60 if len(name) <= 1 else 30 if len(name) <= 5 else 22, weight="bold", fg=ui.PRIMARY)
        self.key_caption.config(text="FISHING-KEY", fg=ui.TERTIARY)

    def start_capture(self):
        if self.proc or self.capturing:
            return
        self.capturing = True
        self.key_label.config(text="Press a key …", size=14, weight="semibold", fg=ui.MOOD["waiting"])
        self.key_caption.config(text="ESC: CANCEL", fg=ui.MOOD["waiting"])
        self.root.bind("<KeyPress>", self.on_key)
        self.root.focus_force()

    def stop_capture(self):
        self.capturing = False
        self.root.unbind("<KeyPress>")
        self.show_key()

    def on_key(self, e):
        # tkinter's keycode is the Windows virtual-key code; modifiers alone do not count
        if e.keysym in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Caps_Lock", "Win_L", "Win_R"):
            return "break"
        if e.keysym != "Escape":
            d = read_settings(); d["KEYCODE_WIN"] = int(e.keycode); write_settings(d)
        self.stop_capture()
        return "break"

    def on_click(self, e):
        if self.capturing and self.key_label.item not in self.cv.find_withtag("current"):
            self.stop_capture()

    # ---- game sounds -------------------------------------------------------------------------------------------
    def check_sounds(self):
        if self.sounds_proc:
            return
        self.sounds_ready = False
        self.style_button(title="Preparing …", color=ui.GRAY); self.button.config(state="disabled")
        self.set_mood("waiting", "Checking game sounds …")
        if not os.path.exists(PY):
            return self.sounds_done(None, "Python environment missing - run setup_win.bat first")
        n = [0]

        def run():
            try:
                p = subprocess.Popen([PY, "-u", os.path.join(HERE, "sounds.py")], cwd=HERE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, creationflags=NO_WINDOW)
                self.sounds_proc = p
                for line in p.stdout:
                    if line.startswith("Downloading"):
                        n[0] += 1
                        self.root.after(0, lambda c=n[0]: self.set_mood("waiting", f"Downloading game sounds ({c}) …"))
                p.wait()
                self.root.after(0, lambda: self.sounds_done(p.returncode, None))
            except Exception as ex:
                self.root.after(0, lambda msg=str(ex): self.sounds_done(None, msg))
        threading.Thread(target=run, daemon=True).start()

    def sounds_done(self, code, error):
        self.sounds_proc = None
        self.button.config(state="normal")
        if code == 0:
            self.sounds_ready = True
            self.style_button(); self.set_mood("idle", "Stopped")
        else:
            self.style_button(title="Retry download", color=ui.ORANGE)
            self.set_mood("error", error or "Sound download failed - check your internet connection")

    # ---- run loop -----------------------------------------------------------------------------------------------
    def toggle(self):
        if not self.sounds_ready:
            return self.check_sounds()
        self.stop() if self.proc else self.start()

    def start(self):
        if not self.sounds_ready or self.proc:
            return
        if self.capturing:
            self.stop_capture()
        for need in (PY, os.path.join(HERE, "audiotap_win.exe")):
            if not os.path.exists(need):
                return self.set_mood("error", "Not set up - run setup_win.bat first")
        self.user_stopped = self.stop_notified = False
        self.set_hint("Do not minimize WoW")
        try:
            p = subprocess.Popen([PY, "-u", os.path.join(HERE, "fish.py"), "--watch-stdin"], cwd=HERE, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        except Exception as ex:
            return self.set_mood("error", f"Error: {ex}")
        self.proc = p
        self.start_time = time.time()
        self.style_button(running=True)
        self.set_mood("waiting", "Starting …")
        self.key_label.config(fg=ui.QUATERNARY)
        threading.Thread(target=self.reader, args=(p,), daemon=True).start()

    def reader(self, p):
        for raw in p.stdout:
            self.out.put((p, raw.decode("utf-8", "replace").strip()))
        p.wait()
        self.out.put((p, None))

    def stop(self):
        p = self.proc
        if not p:
            return
        self.user_stopped = True
        try:
            p.stdin.write(b"stop\n"); p.stdin.flush()
        except Exception:
            pass
        self.set_mood("waiting", "Stopping …")
        self.root.after(5000, lambda: p.poll() is None and p.terminate())

    def finished(self, p):
        if p is not self.proc:
            return
        self.proc = None
        if self.start_time:
            self.accumulated += time.time() - self.start_time
        self.start_time = None
        self.style_button()
        self.key_label.config(fg=ui.PRIMARY)
        if self.mood != "error":
            self.set_mood("idle", "Stopped")
            if not self.user_stopped and not self.stop_notified:
                self.stop_notified = True
                self.notify("The loop ended unexpectedly.")

    def notify(self, reason):
        """No toast without extra packages: beep, bring the window forward and flash it in the taskbar."""
        self.root.bell()
        try:
            self.root.deiconify(); self.root.lift()
            if sys.platform == "win32":
                import ctypes
                ctypes.windll.user32.FlashWindow(ctypes.windll.user32.GetParent(self.root.winfo_id()), True)
        except Exception:
            pass
        self.flash_hint("Stopped: " + reason)

    def poll(self):
        try:
            while True:
                p, line = self.out.get_nowait()
                if line is None:
                    self.finished(p)
                elif p is self.proc:
                    self.handle(line)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def handle(self, l):
        if "Casting" in l:
            self.set_mood("waiting", "Casting …")
        elif "BITE after" in l:
            self.set_mood("bite", "Looting …")
            rest = l.split("BITE after ", 1)[1]
            text = "Last bite: " + rest.split("s", 1)[0] + " s"
            if "loudness " in rest:
                digits = "".join(ch for ch in rest.split("loudness ", 1)[1].split(",")[0].split(")")[0] if ch.isdigit())
                if digits:
                    text += " · loudness " + digits
            self.last_bite.config(text=text)
            self.set_hint("Do not minimize WoW")
        elif l.startswith("reeled in"):
            self.catches += 1
        elif l.startswith("Random pause:"):
            try:
                secs = float(l.split(":", 1)[1].strip().rstrip("s"))
            except ValueError:
                secs = 0
            self.pause_until = time.time() + secs
            self.set_mood("pause", f"Random pause · {math.ceil(secs)} s")
        elif l.startswith("Timeout"):
            self.timeouts += 1
            self.set_mood("waiting", "No bite – casting again")
        elif l.startswith("Loudness:"):
            self.last_bite.config(text="Timeout: " + l.replace("Loudness:", "Loudness").strip())
        elif l.startswith("Audio ok"):
            self.set_mood("waiting", "Audio ok")
        elif l.startswith("Starting") or l.startswith("Waiting for bite"):
            self.set_mood("waiting", "Waiting for bite …")
        elif l.startswith("ERROR") or "Traceback" in l:
            reason = l[7:] if l.startswith("ERROR: ") else l
            self.set_mood("error", "Stopped: " + reason)
            if not self.stop_notified:
                self.stop_notified = True
                self.notify(reason)
        self.update_counters()

    def tick(self):
        if self.start_time and self.proc:
            t = int(self.accumulated + time.time() - self.start_time)
            self.time_val.config(text=f"{t // 3600:02d}:{t // 60 % 60:02d}:{t % 60:02d}")
            if self.mood == "pause" and self.pause_until:
                left = max(0, math.ceil(self.pause_until - time.time()))
                if left > 0:
                    self.status.config(text=f"Random pause · {left} s")
                else:
                    self.pause_until = None
                    self.set_mood("waiting", "Waiting for next cast …")
        self.root.after(1000, self.tick)

    def quit(self):
        if self.proc:
            try:
                self.proc.stdin.write(b"stop\n"); self.proc.stdin.flush()
                self.proc.wait(timeout=3)
            except Exception:
                self.proc.terminate()
        self.root.destroy()

    # ---- settings window -----------------------------------------------------------------------------------------
    def load_defaults(self):
        try:
            out = subprocess.run([PY, os.path.join(HERE, "fish.py"), "--defaults"], cwd=HERE, capture_output=True, text=True,
                                 timeout=30, creationflags=NO_WINDOW).stdout
            return json.loads(out.strip().splitlines()[-1])
        except Exception:
            return None

    def open_settings(self):
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.lift(); return
        defaults = self.load_defaults()
        if defaults is None:
            from tkinter import messagebox
            messagebox.showerror("Settings", "Running fish.py --defaults failed. Is the Python environment (.venv) set up?")
            return
        SettingsWindow(self, defaults)


def fmt(v):
    return str(int(v)) if float(v) == int(v) and abs(v) < 1e9 else str(v)


def wrap(text, size, width_pt, max_lines):
    """Word-wrap text to the given width (points); too long text ends with ..."""
    import tkinter.font as tkfont
    f = tkfont.Font(font=ui.font(size))
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if f.measure(trial) <= px(width_pt) or not cur:
            cur = trial
        else:
            lines.append(cur); cur = word
    lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]; lines[-1] = lines[-1].rstrip(".") + "\u2026"
    return lines


UNIT_NAMES = {"s": "seconds", "catches": "catches"}


class SettingsWindow:
    """Same layout as the Mac app's settings window (580 x 700 points, sections, rows with dividers, button bar)."""
    def __init__(self, panel, defaults):
        self.panel, self.defaults = panel, defaults
        self.win = w = tk.Toplevel(panel.root)
        panel.settings_win = w
        w.title("Settings"); w.configure(bg=ui.S_BG); w.resizable(False, False); w.transient(panel.root)
        w.geometry(f"{px(580)}x{min(px(700), w.winfo_screenheight() - px(110))}")
        ui.dark_titlebar(w)
        self.vars = {}
        self.build_bar(w)
        self.cv = cv = tk.Canvas(w, bg=ui.S_BG, highlightthickness=0)
        cv.pack(side="top", fill="both", expand=True)
        w.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 * (e.delta // 120), "units"))
        saved = read_settings()
        if "MIN_LOUDNESS" not in saved and isinstance(saved.get("SENSITIVITY"), (int, float)):
            saved["MIN_LOUDNESS"] = 100 - saved["SENSITIVITY"]
        y = 18                                         # baseline of the first section header
        for title, rows in SECTIONS:
            ui.CText(cv, 24, y, title.upper(), 11, "semibold", ui.SECONDARY, "w")
            top = y + 3
            for i, (key, name, hint, kind, unit, minimum) in enumerate(rows):
                suffix = f" ({UNIT_NAMES.get(unit, unit)})" if unit else ""
                lines = wrap(hint + suffix, 11, 366, 4 if kind == "slider" else 2)
                ui.CText(cv, 24, top + 21, name, 13, "regular", ui.PRIMARY, "w")
                for n, line in enumerate(lines):
                    ui.CText(cv, 24, top + 37 + 14 * n, line, 11, "regular", ui.SECONDARY, "w")
                bottom = top + 37 + 14 * (len(lines) - 1) + 5
                self.control(cv, key, kind, saved.get(key, defaults.get(key)), (top + bottom) / 2)
                if i < len(rows) - 1:
                    cv.create_line(px(24), px(bottom), px(556), px(bottom), fill=ui.S_LINE)
                    top = bottom + 1
                else:
                    y = bottom + 38
        cv.configure(scrollregion=(0, 0, px(580), px(y - 22)))

    def build_bar(self, w):
        bar = tk.Canvas(w, height=px(72), bg=ui.S_BAR, highlightthickness=0)
        bar.pack(side="bottom", fill="x")
        bar.create_line(0, 0, px(600), 0, fill=ui.S_LINE)
        self.msg = ui.CText(bar, 24, 25, "", 12, "regular", ui.MOOD["error"], "w", maxw=532)
        for x, bw, text, bg, cmd in ((24, 123, "Restore defaults", ui.BTN, self.restore), (380, 84, "Cancel", ui.BTN, w.destroy),
                                     (472, 84, "Save", ui.BLUE, self.save)):
            b = ui.RButton(bar, bw, 24, 6, text, bg, size=13, weight="regular", command=cmd, parent_bg=ui.S_BAR)
            bar.create_window(px(x), px(32), anchor="nw", window=b)
        w.bind("<Escape>", lambda e: w.destroy())

    def control(self, cv, key, kind, value, mid):
        """The input on the right of a row (right edge at 556 points, 150 points wide column)."""
        if kind == "bool":
            v = tk.BooleanVar(value=bool(value)); self.vars[key] = (kind, [v])
            cv.create_window(px(556), px(mid), anchor="e", window=ui.Switch(cv, v))
        elif kind == "slider":
            v = tk.DoubleVar(value=float(value)); self.vars[key] = (kind, [v])
            lab = ui.CText(cv, 556, mid + 5, fmt(round(float(value))), 13, "regular", ui.PRIMARY, "e")
            sl = ui.Slider(cv, v, 112, command=lambda x: lab.config(text=fmt(round(x))))
            v.trace_add("write", lambda *_: lab.config(text=fmt(round(float(v.get())))))
            cv.create_window(px(526), px(mid), anchor="e", window=sl)
        else:
            vals = list(value) if kind in ("range", "rangeint") else [value]
            vs = [tk.StringVar(value=fmt(x)) for x in vals]; self.vars[key] = (kind, vs)
            cv.create_window(px(556), px(mid), anchor="e", window=ui.FieldBox(cv, vs[-1]))
            if len(vs) == 2:
                ui.CText(cv, 484, mid + 5, "\u2013", 13, "regular", ui.SECONDARY, "c")
                cv.create_window(px(476), px(mid), anchor="e", window=ui.FieldBox(cv, vs[0]))

    def say(self, text, ok=False):
        self.msg.config(text=text, fg=ui.SECONDARY if ok else ui.MOOD["error"])

    def restore(self):
        for key, (kind, vs) in self.vars.items():
            d = self.defaults.get(key)
            if kind == "bool":
                vs[0].set(bool(d))
            elif kind == "slider":
                vs[0].set(float(d))
            else:
                for sv, x in zip(vs, list(d) if isinstance(d, (list, tuple)) else [d]):
                    sv.set(fmt(x))
        self.say("Defaults loaded. Press Save to apply them.", ok=True)

    def save(self):
        out = read_settings()
        mins = {k: m for _, rows in SECTIONS for k, _, _, _, _, m in rows}
        titles = {k: n for _, rows in SECTIONS for k, n, _, _, _, _ in rows}
        for key, (kind, vs) in self.vars.items():
            try:
                if kind == "bool":
                    out[key] = bool(vs[0].get()); continue
                if kind == "slider":
                    out[key] = int(round(vs[0].get())); continue
                nums = [float(sv.get().strip().replace(",", ".")) for sv in vs]
            except ValueError:
                return self.say(f"{titles[key]}: please enter numbers only")
            if any(n < mins[key] for n in nums):
                return self.say(f"{titles[key]}: must be at least {fmt(mins[key])}")
            if kind in ("int", "rangeint") and any(n != int(n) for n in nums):
                return self.say(f"{titles[key]}: whole numbers only")
            if len(nums) == 2 and nums[0] > nums[1]:
                return self.say(f"{titles[key]}: the first value must not be larger than the second")
            if kind in ("int", "rangeint"):
                nums = [int(n) for n in nums]
            out[key] = nums if len(nums) == 2 else nums[0]
        write_settings(out)
        self.win.destroy()
        self.panel.flash_hint("Settings saved \u2013 audio applies from the next cast")



if __name__ == "__main__":
    Panel().root.mainloop()
