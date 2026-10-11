"""Native launcher for the packaged Mac proof of concept."""
import contextlib
import json
import os
from pathlib import Path
import queue
import runpy
import shutil
import sys
import tempfile
import threading

import cv2
import numpy as np
from fishing_bot.learning import Learner
from fishing_bot.engine import Engine
from fishing_bot.macos import MacDesktop, permissions, request_permissions
from fishing_bot.feedback_mac import classify
from fishing_bot.capture_mac import capture_window

BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if "--self-test" in sys.argv:
    import tkinter as tk
    preview = tk.Tk()
    preview.withdraw()
    preview.destroy()
    with tempfile.TemporaryDirectory() as folder:
        learner = Learner(folder)
        learner.begin(np.full((100, 100, 3), 100, np.uint8), .72)
        learner.finish("confirmed")
        assert Learner(folder).state["scenes"]
    assert (BUNDLE / "scripts" / "poc-fish.py").exists()
    assert (BUNDLE / "seed-profile" / "calibration.json").exists()
    Path(sys.argv[-1]).write_text(json.dumps({"package": "PASS", "learning_persistence": "PASS", "game_inputs": 0}))
    raise SystemExit(0)

import tkinter as tk
from tkinter import ttk

ROOT = Path(os.environ.get("FISHING_ROOT", str(Path.home() / "Library" / "Application Support" / "ForeverFishing")))
profile = ROOT / "artifacts" / "live" / "poc-state"
if not profile.exists():
    profile.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(BUNDLE / "seed-profile", profile)
os.environ["FISHING_ROOT"] = str(ROOT)
window = tk.Tk()
window.title("Forever Fishing — Lernender Mac-PoC")
window.geometry("620x330")
messages = queue.Queue()
status = tk.StringVar(value="Startet in 3 Sekunden im vorhandenen Spiel. Escape stoppt.")
ttk.Label(window, textvariable=status, wraplength=590).pack(padx=15, pady=15)
log = tk.Text(window, height=10, state="disabled")
log.pack(fill="both", expand=True, padx=15)
running = False


class Output:
    def write(self, value):
        if value.strip():
            messages.put(value)
        return len(value)

    def flush(self):
        pass


def worker():
    try:
        sys.argv = ["poc-fish.py", "--cycles", "0"]
        with contextlib.redirect_stdout(Output()):
            runpy.run_path(str(BUNDLE / "scripts" / "poc-fish.py"), run_name="__main__")
        messages.put("DONE: Lauf beendet.")
    except Exception as error:
        messages.put("DONE: " + str(error))


def start():
    global running
    if running:
        return
    if not all(permissions()):
        setup_permissions()
        return
    running = True
    window.withdraw()
    threading.Thread(target=worker, daemon=True).start()


def cancel():
    if auto_start is not None:
        window.after_cancel(auto_start)
    status.set("Automatischer Start abgebrochen. Start ist weiterhin möglich.")


def setup_permissions():
    cancel()
    request_permissions()
    status.set("Datenschutz & Sicherheit: ForeverFishing unter Bedienungshilfen und Bildschirm- & Systemaudioaufnahme aktivieren. Danach App neu öffnen.")


ttk.Button(window, text="Start", command=start).pack(side="left", padx=15, pady=10)
ttk.Button(window, text="Berechtigungen", command=setup_permissions).pack(side="left", pady=10)
ttk.Button(window, text="Automatischen Start abbrechen", command=cancel).pack(side="right", padx=15, pady=10)
auto_start = window.after(3000, start) if not any(a in sys.argv for a in ("--preview", "--permissions-only")) else None
if "--permissions-only" in sys.argv:
    status.set("Berechtigungen einrichten. Der Bot wird dabei nicht gestartet.")


def poll():
    global running
    while not messages.empty():
        text = messages.get_nowait()
        log.configure(state="normal")
        log.insert("end", text + "\n")
        if int(log.index("end-1c").split(".")[0]) > 150:
            log.delete("1.0", "50.0")
        log.see("end")
        log.configure(state="disabled")
        if text.startswith("DONE:"):
            running = False
            status.set(text[6:])
            window.deiconify()
    window.after(200, poll)


poll()
window.mainloop()
