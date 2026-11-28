"""Mini window for Windows (tkinter, ships with Python): start/stop for fish.py, shows status and counters.
The counterpart of FishingPanel.swift; it reads the same output lines of fish.py and edits the same settings.json.
Start it with start_win.bat (no console window) or:  .venv\\Scripts\\pythonw.exe panel_win.py"""
import json, math, os, queue, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
SETTINGS = os.path.join(HERE, "settings.json")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

BG, FG, DIM, DIMMER = "#1e1e1e", "#f2f2f2", "#9a9a9a", "#6b6b6b"
MOOD = {"idle": "#8e8e93", "waiting": "#0a84ff", "bite": "#30d158", "pause": "#bf5af2", "error": "#ff453a"}
GREEN, RED, GRAY, ORANGE = "#2a9d4a", "#d63a30", "#6b6b6b", "#d98a00"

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
    ("Keys", [
        ("KEY_FOREGROUND", "Bring WoW to the front", "Only if the key does nothing in the default mode: bring WoW to the front "
         "and type the key with SendInput", "bool", "", 0),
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
        r.configure(bg=BG)
        r.resizable(False, False)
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

    # ---- layout ----------------------------------------------------------------------------------------------
    def build(self):
        r = self.root
        top = tk.Frame(r, bg=BG); top.pack(fill="x", padx=18, pady=(16, 0))
        self.dot = tk.Canvas(top, width=12, height=12, bg=BG, highlightthickness=0)
        self.dot.pack(side="left"); self.dot_item = self.dot.create_oval(1, 1, 11, 11, fill=MOOD["idle"], width=0)
        self.status = tk.Label(top, text="", bg=BG, fg=DIM, font=("Segoe UI", 10, "bold"), anchor="w", width=24)
        self.status.pack(side="left", padx=(8, 0), fill="x", expand=True)
        gear = tk.Label(top, text="⚙", bg=BG, fg=DIM, font=("Segoe UI Symbol", 14), cursor="hand2")
        gear.pack(side="right"); gear.bind("<Button-1>", lambda e: self.open_settings())

        mid = tk.Frame(r, bg=BG); mid.pack(fill="x", padx=18, pady=(14, 0))
        left = tk.Frame(mid, bg=BG); left.pack(side="left")
        self.big = tk.Label(left, text="0", bg=BG, fg=FG, font=("Segoe UI", 44, "bold")); self.big.pack(anchor="w")
        tk.Label(left, text="CATCHES", bg=BG, fg=DIMMER, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        right = tk.Frame(mid, bg=BG); right.pack(side="right", anchor="n")
        self.key_label = tk.Label(right, text="", bg=BG, fg=FG, font=("Segoe UI", 34, "bold"), cursor="hand2")
        self.key_label.pack(anchor="e")
        self.key_label.bind("<Double-Button-1>", lambda e: self.start_capture())
        self.key_caption = tk.Label(right, text="FISHING KEY", bg=BG, fg=DIMMER, font=("Segoe UI", 8, "bold"))
        self.key_caption.pack(anchor="e")

        tiles = tk.Frame(r, bg=BG); tiles.pack(fill="x", padx=18, pady=(14, 0))
        self.timeout_val = self.tile(tiles, "Timeouts", "0", "left")
        self.time_val = self.tile(tiles, "Runtime", "00:00:00", "right")

        self.last_bite = tk.Label(r, text="No bite yet", bg=BG, fg=DIMMER, font=("Segoe UI", 9)); self.last_bite.pack(pady=(14, 0))
        self.button = tk.Button(r, text="Start", font=("Segoe UI", 11, "bold"), fg="white", relief="flat", bd=0,
                                activeforeground="white", cursor="hand2", command=self.toggle)
        self.button.pack(fill="x", padx=18, pady=(10, 0), ipady=10)
        foot = tk.Frame(r, bg=BG); foot.pack(fill="x", padx=18, pady=(8, 0))
        self.hint = tk.Label(foot, text=self.base_hint, bg=BG, fg=DIMMER, font=("Segoe UI", 8), anchor="w")
        self.hint.pack(side="left")
        reset = tk.Label(foot, text="↺ reset", bg=BG, fg=DIMMER, font=("Segoe UI", 8), cursor="hand2")
        reset.pack(side="right"); reset.bind("<Button-1>", lambda e: self.reset_counters())
        tk.Frame(r, bg=BG, height=14).pack()
        r.bind("<Button-1>", self.on_click, add="+")
        r.update_idletasks()
        r.geometry(f"{max(340, r.winfo_reqwidth())}x{r.winfo_reqheight()}")      # fixed size, exactly what the content needs

    def tile(self, parent, caption, value, side):
        f = tk.Frame(parent, bg="#2a2a2c", padx=14, pady=8); f.pack(side=side, expand=True, fill="x", padx=(0, 6) if side == "left" else (6, 0))
        v = tk.Label(f, text=value, bg="#2a2a2c", fg=FG, font=("Consolas", 14, "bold")); v.pack()
        tk.Label(f, text=caption.upper(), bg="#2a2a2c", fg=DIMMER, font=("Segoe UI", 7, "bold")).pack()
        return v

    # ---- state ------------------------------------------------------------------------------------------------
    def set_mood(self, mood, text):
        self.mood = mood
        self.dot.itemconfig(self.dot_item, fill=MOOD[mood])
        self.status.config(text=text, fg=DIM if mood == "idle" else FG)

    def style_button(self, running=False, title=None, color=None):
        self.button.config(text=title or ("Stop" if running else "Start"), bg=color or (RED if running else GREEN),
                           activebackground=color or (RED if running else GREEN))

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
        self.key_label.config(text=name, font=("Segoe UI", 34 if len(name) <= 1 else 20 if len(name) <= 5 else 14, "bold"), fg=FG)
        self.key_caption.config(text="FISHING KEY", fg=DIMMER)

    def start_capture(self):
        if self.proc or self.capturing:
            return
        self.capturing = True
        self.key_label.config(text="Press a key …", font=("Segoe UI", 11, "bold"), fg=MOOD["waiting"])
        self.key_caption.config(text="ESC: CANCEL", fg=MOOD["waiting"])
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
        if self.capturing and e.widget is not self.key_label:
            self.stop_capture()

    # ---- game sounds -------------------------------------------------------------------------------------------
    def check_sounds(self):
        if self.sounds_proc:
            return
        self.sounds_ready = False
        self.style_button(title="Preparing …", color=GRAY); self.button.config(state="disabled")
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
                self.root.after(0, lambda: self.sounds_done(None, str(ex)))
        threading.Thread(target=run, daemon=True).start()

    def sounds_done(self, code, error):
        self.sounds_proc = None
        self.button.config(state="normal")
        if code == 0:
            self.sounds_ready = True
            self.style_button(); self.set_mood("idle", "Stopped")
        else:
            self.style_button(title="Retry download", color=ORANGE)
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
        self.key_label.config(fg=DIMMER)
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
        self.key_label.config(fg=FG)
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


class SettingsWindow:
    def __init__(self, panel, defaults):
        self.panel, self.defaults = panel, defaults
        self.win = w = tk.Toplevel(panel.root)
        panel.settings_win = w
        w.title("Settings"); w.configure(bg=BG); w.geometry("520x640"); w.transient(panel.root)
        self.vars = {}
        footer = tk.Frame(w, bg=BG); footer.pack(side="bottom", fill="x", padx=16, pady=12)
        self.msg = tk.Label(w, text="", bg=BG, fg=MOOD["error"], font=("Segoe UI", 9), anchor="w", wraplength=480)
        self.msg.pack(side="bottom", fill="x", padx=16)
        for text, cmd, side in (("Save", self.save, "right"), ("Cancel", w.destroy, "right"), ("Restore defaults", self.restore, "left")):
            tk.Button(footer, text=text, command=cmd, relief="flat", bg="#3a3a3c", fg=FG, activebackground="#4a4a4c",
                      activeforeground=FG, padx=12, pady=4).pack(side=side, padx=4)
        canvas = tk.Canvas(w, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(w, orient="vertical", command=canvas.yview)
        body = tk.Frame(canvas, bg=BG)
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=body, anchor="nw", width=480)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(16, 0)); sb.pack(side="right", fill="y")
        w.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-1 * (e.delta // 120), "units"))
        saved = read_settings()
        if "MIN_LOUDNESS" not in saved and isinstance(saved.get("SENSITIVITY"), (int, float)):
            saved["MIN_LOUDNESS"] = 100 - saved["SENSITIVITY"]
        for title, rows in SECTIONS:
            tk.Label(body, text=title.upper(), bg=BG, fg=DIMMER, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(14, 2))
            for key, name, hint, kind, unit, minimum in rows:
                self.row(body, key, name, hint, kind, unit, saved.get(key, defaults.get(key)))

    def row(self, parent, key, name, hint, kind, unit, value):
        f = tk.Frame(parent, bg=BG); f.pack(fill="x", pady=4)
        tk.Label(f, text=name, bg=BG, fg=FG, font=("Segoe UI", 10)).grid(row=0, column=0, sticky="w")
        ctl = tk.Frame(f, bg=BG); ctl.grid(row=0, column=1, sticky="e"); f.columnconfigure(0, weight=1)
        if kind == "bool":
            v = tk.BooleanVar(value=bool(value)); self.vars[key] = (kind, [v])
            tk.Checkbutton(ctl, variable=v, bg=BG, activebackground=BG, selectcolor="#3a3a3c", fg=FG).pack()
        elif kind == "slider":
            v = tk.DoubleVar(value=float(value)); self.vars[key] = (kind, [v])
            lab = tk.Label(ctl, text=fmt(value), bg=BG, fg=FG, width=4); lab.pack(side="right")
            tk.Scale(ctl, variable=v, from_=0, to=100, orient="horizontal", showvalue=False, length=180, bg=BG, fg=FG,
                     highlightthickness=0, troughcolor="#3a3a3c", command=lambda x, l=lab: l.config(text=fmt(float(x)))).pack(side="right")
        else:
            vals = list(value) if kind in ("range", "rangeint") else [value]
            vs = [tk.StringVar(value=fmt(x)) for x in vals]; self.vars[key] = (kind, vs)
            for i, sv in enumerate(vs):
                if i:
                    tk.Label(ctl, text=" – ", bg=BG, fg=DIM).pack(side="left")
                tk.Entry(ctl, textvariable=sv, width=7, justify="right", bg="#2a2a2c", fg=FG, insertbackground=FG, relief="flat").pack(side="left")
            if unit:
                tk.Label(ctl, text=" " + unit, bg=BG, fg=DIM, width=7, anchor="w").pack(side="left")
        tk.Label(f, text=hint, bg=BG, fg=DIMMER, font=("Segoe UI", 8), wraplength=460, justify="left").grid(row=1, column=0, columnspan=2, sticky="w")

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
        self.msg.config(text="Defaults restored - press Save to keep them.", fg=MOOD["bite"])

    def save(self):
        out = read_settings()
        mins = {k: m for _, rows in SECTIONS for k, _, _, _, _, m in rows}
        for key, (kind, vs) in self.vars.items():
            try:
                if kind == "bool":
                    out[key] = bool(vs[0].get()); continue
                if kind == "slider":
                    out[key] = int(round(vs[0].get())); continue
                nums = [float(sv.get().replace(",", ".")) for sv in vs]
            except ValueError:
                return self.msg.config(text=f"{key}: please enter numbers only.", fg=MOOD["error"])
            if any(n < mins[key] for n in nums):
                return self.msg.config(text=f"{key}: must be at least {fmt(mins[key])}.", fg=MOOD["error"])
            if len(nums) == 2 and nums[0] > nums[1]:
                return self.msg.config(text=f"{key}: the first value must not be larger than the second.", fg=MOOD["error"])
            if kind in ("int", "rangeint"):
                nums = [int(n) for n in nums]
            out[key] = nums if len(nums) == 2 else nums[0]
        write_settings(out)
        self.win.destroy()
        self.panel.flash_hint("Saved - applies from the next start")


if __name__ == "__main__":
    Panel().root.mainloop()
