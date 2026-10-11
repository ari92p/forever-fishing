import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import cv2
from PIL import Image, ImageTk

from .config import Config, atomic_json, data_dir
from .engine import Engine
from .vision import Detector
from .learning import Learner


def desktop_for(title, input_required=True):
    if sys.platform == "win32":
        from .windows import WindowsDesktop
        return WindowsDesktop(title)
    if sys.platform == "darwin":
        from .macos import MacDesktop
        return MacDesktop(title, input_required=input_required)
    raise RuntimeError("Live-Betrieb wird für Windows und macOS unterstützt.")


class Selection(tk.Toplevel):
    def __init__(self, parent, frame, callback):
        super().__init__(parent)
        self.title("1. Wasserbereich markieren · 2. Schwimmer eng markieren")
        self.frame, self.callback = frame, callback
        h, w = frame.shape[:2]
        self.scale = min(1.0, 1100/w, 650/h)
        image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).resize((int(w*self.scale), int(h*self.scale)))
        self.picture = ImageTk.PhotoImage(image)
        self.canvas = tk.Canvas(self, width=image.width, height=image.height, cursor="crosshair")
        self.canvas.pack()
        self.canvas.create_image(0, 0, image=self.picture, anchor="nw")
        self.label = ttk.Label(self, text="Wasserbereich ziehen; UI, Ufer und eigenen Charakter aussparen.")
        self.label.pack(pady=8)
        self.canvas.bind("<ButtonPress-1>", self.down)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.up)
        self.anchor = None
        self.rectangle = None
        self.region = None

    def down(self, event):
        self.anchor = (event.x, event.y)
        self.rectangle = self.canvas.create_rectangle(event.x, event.y, event.x, event.y, outline="#00e6ab", width=2)

    def drag(self, event):
        if self.anchor:
            self.canvas.coords(self.rectangle, *self.anchor, event.x, event.y)

    def up(self, event):
        if not self.anchor:
            return
        h, w = self.frame.shape[:2]
        x1, x2 = sorted((self.anchor[0], event.x))
        y1, y2 = sorted((self.anchor[1], event.y))
        x1, x2 = max(0, int(x1/self.scale)), min(w, int(x2/self.scale))
        y1, y2 = max(0, int(y1/self.scale)), min(h, int(y2/self.scale))
        self.anchor = None
        if x2-x1 < 8 or y2-y1 < 8:
            self.canvas.delete(self.rectangle)
            return
        if self.region is None:
            if x2-x1 < 100 or y2-y1 < 100:
                messagebox.showerror("Bereich", "Wasserbereich mindestens 100 × 100 Pixel.", parent=self)
                self.canvas.delete(self.rectangle)
                return
            self.region = (x1/w, y1/h, (x2-x1)/w, (y2-y1)/h)
            self.label.configure(text="Jetzt den sichtbaren eigenen Schwimmer eng markieren (ca. 15–50 Pixel).")
        else:
            rx, ry, rw, rh = self.region
            if not (x1 >= int(rx*w) and y1 >= int(ry*h) and x2 <= int((rx+rw)*w)+1 and y2 <= int((ry+rh)*h)+1):
                messagebox.showerror("Vorlage", "Schwimmer muss innerhalb des Wasserbereichs liegen.", parent=self)
                return
            template = self.frame[y1:y2, x1:x2]
            try:
                Detector(template)
                self.callback(self.region, template, (w, h))
            except Exception as error:
                messagebox.showerror("Vorlage", str(error), parent=self)
                return
            self.destroy()


class App:
    def __init__(self, root):
        self.root = root
        self.folder = data_dir()
        self.events = queue.Queue(maxsize=250)
        self.stop = threading.Event()
        self.worker = None
        self.config = Config.load(self.folder / "config.json")
        self.logger = logging.getLogger("forever-fishing")
        self.logger.setLevel(logging.INFO)
        handler = RotatingFileHandler(self.folder / "session.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        self.logger.addHandler(handler)
        root.title("Forever Fishing · Bildschirm-Automatisierung")
        root.geometry("660x440")
        root.minsize(600, 400)
        body = ttk.Frame(root, padding=24)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="FOREVER FISHING", font=("Segoe UI", 23, "bold")).pack(anchor="w")
        ttk.Label(body, text="Adaptiver Schwimmer-Beobachter · Escape stoppt", font=("Segoe UI", 11)).pack(anchor="w", pady=(3, 18))
        self.title = tk.StringVar(value=self.config.title)
        self.key = tk.StringVar(value=self.config.cast_key)
        row = ttk.Frame(body)
        row.pack(fill="x")
        ttk.Label(row, text="Spielfenstertitel").grid(row=0, column=0, sticky="w")
        ttk.Label(row, text="Angeltaste").grid(row=0, column=1, sticky="w", padx=12)
        self.title_entry = ttk.Entry(row, textvariable=self.title, width=39)
        self.title_entry.grid(row=1, column=0, sticky="w", pady=5)
        self.key_entry = ttk.Entry(row, textvariable=self.key, width=10)
        self.key_entry.grid(row=1, column=1, padx=12)
        controls = ttk.Frame(body)
        controls.pack(fill="x", pady=18)
        self.setup_button = ttk.Button(controls, text="Einmalig einrichten", command=self.calibrate)
        self.setup_button.pack(side="left")
        self.start_button = ttk.Button(controls, text="▶ Start", command=self.start)
        self.start_button.pack(side="left", padx=10)
        ttk.Button(controls, text="■ Stopp", command=self.stop.set).pack(side="left")
        self.status = tk.StringVar(value="Bereit" if (self.folder / "bobber.png").exists() else "Einrichtung benötigt")
        ttk.Label(body, textvariable=self.status, wraplength=590, font=("Segoe UI", 12)).pack(anchor="w", pady=8)
        self.stats = tk.StringVar(value="Würfe: 0   Einholversuche: 0   Verpasst: 0")
        ttk.Label(body, textvariable=self.stats).pack(anchor="w", pady=8)
        ttk.Label(body, text="Zum Einrichten: im Spiel ans Wasser stellen, Angel auswerfen,\nEinrichtung klicken und binnen 5 Sekunden zum Spiel wechseln.\nBeim Start ebenfalls zum Spiel wechseln. Autoloot muss aktiviert sein.", wraplength=590).pack(anchor="w", pady=10)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def emit(self, kind, data):
        self.logger.info("%s %s", kind, json.dumps(data, ensure_ascii=False))
        try:
            self.events.put_nowait((kind, data))
        except queue.Full:
            pass

    def settings(self):
        self.config.title = self.title.get().strip()
        self.config.cast_key = self.key.get().strip()
        self.config.save(self.folder / "config.json")

    def launch(self, target):
        if self.worker and self.worker.is_alive():
            return
        try:
            self.settings()
        except Exception as error:
            messagebox.showerror("Einstellungen", str(error))
            return
        self.stop.clear()
        self.worker = threading.Thread(target=target, daemon=True)
        self.worker.start()

    def countdown(self):
        for second in range(5, 0, -1):
            self.emit("status", f"In {second} Sekunden · zum Spiel wechseln")
            if self.stop.wait(1):
                return False
        return True

    def calibrate(self):
        def work():
            desktop = None
            try:
                if self.countdown():
                    desktop = desktop_for(self.config.title, input_required=False)
                    self.events.put(("selection", desktop.screenshot()))
            except Exception as error:
                self.emit("error", str(error))
            finally:
                if desktop:
                    desktop.close()
        self.launch(work)

    def save_selection(self, region, template, size):
        self.config.region = region
        self.config.save(self.folder / "config.json")
        if not cv2.imwrite(str(self.folder / "bobber.png"), template):
            raise RuntimeError("Vorlage konnte nicht gespeichert werden.")
        atomic_json(self.folder / "calibration.json", {"size": size, "title": self.config.title})
        self.status.set("Eingerichtet. Angeln mit Start beginnen.")

    def start(self):
        def work():
            desktop = None
            try:
                template = [cv2.imread(str(p)) for p in sorted(self.folder.glob("bobber*.png"))]
                if not template:
                    raise RuntimeError("Schwimmer-Vorlage fehlt.")
                Detector(template)
                calibration = json.loads((self.folder / "calibration.json").read_text())
                if not self.countdown():
                    return
                desktop = desktop_for(self.config.title)
                if sys.platform == "darwin":
                    desktop.focus()
                if list(desktop.initial[2:]) != calibration["size"] or self.config.title != calibration["title"]:
                    raise RuntimeError("Fenstergröße oder Titel anders als bei Einrichtung. Neu einrichten.")
                learner = Learner(self.folder / "learning") if sys.platform == "win32" else None
                Engine(desktop, self.config, template, self.stop, self.emit, learner=learner).run()
            except Exception as error:
                self.emit("error", str(error))
            finally:
                if desktop:
                    desktop.close()
        self.launch(work)

    def poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "selection":
                    Selection(self.root, data, self.save_selection)
                elif kind == "error":
                    self.status.set(data)
                elif isinstance(data, str):
                    self.status.set(data)
                else:
                    self.status.set({"casting": "Auswerfen", "watching": "Schwimmer erkannt · auf Biss warten", "catch": "Biss erkannt · Einholversuch", "missed": "Kein sicherer Biss · nächster Wurf", "stopped": "Gestoppt"}.get(kind, kind))
                    if "casts" in data:
                        self.stats.set(f"Würfe: {data['casts']}   Versuche: {data['catch_attempts']}   Fänge: {data.get('confirmed_catches', 0)}   Verpasst: {data['missed']}")
        except queue.Empty:
            pass
        active = bool(self.worker and self.worker.is_alive())
        for widget in (self.setup_button, self.start_button, self.title_entry, self.key_entry):
            widget.configure(state="disabled" if active else "normal")
        self.root.after(100, self.poll)

    def close(self):
        self.stop.set()
        if self.worker and self.worker.is_alive():
            self.root.after(100, self.close)
        else:
            self.root.destroy()


def main():
    if sys.platform == "win32":
        import ctypes
        user = ctypes.WinDLL("user32")
        user.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    root = tk.Tk()
    try:
        App(root)
    except Exception as error:
        messagebox.showerror("Startfehler", str(error))
        root.destroy()
        return
    root.mainloop()
