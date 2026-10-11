"""Read-only live PoC. No gameplay inputs and no game launch."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

import cv2
from PIL import Image, ImageTk

from .vision import BiteMonitor


def main():
    from .capture_mac import capture_window, game_windows
    root = tk.Tk()
    root.title("Forever Fishing · Live-PoC (nur beobachten)")
    root.geometry("680x540")
    body = ttk.Frame(root, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="LIVE PROOF OF CONCEPT", font=("Helvetica", 20, "bold")).pack(anchor="w")
    ttk.Label(body, text="Echte Wasseraufnahme · keine Spielsteuerung").pack(anchor="w", pady=(4, 12))
    canvas = tk.Label(body)
    canvas.pack()
    status = tk.StringVar(value="Verbinde mit laufendem WoW-Fenster …")
    ttk.Label(body, textvariable=status, wraplength=620).pack(anchor="w", pady=12)
    ttk.Label(body, text="Misst Wasserbewegung und adaptive Schwelle an einem markierten Testpunkt.\nEine Bewegung dort ist noch kein Bissnachweis; kein Schwimmer kalibriert.", wraplength=620).pack(anchor="w")
    events = queue.Queue(maxsize=2)
    stop = threading.Event()

    def work():
        monitor = None
        window = None
        while not stop.is_set():
            started = time.monotonic()
            try:
                windows = game_windows()
                if len(windows) != 1:
                    raise RuntimeError("Kein eindeutiges sichtbares WoW-Fenster.")
                number = windows[0]["kCGWindowNumber"]
                frame = capture_window(number)
                h, w = frame.shape[:2]
                frame = cv2.resize(frame[int(h*.2):int(h*.65), int(w*.25):int(w*.7)], (600, 340))
                if monitor is None or window != number:
                    monitor = BiteMonitor(frame, (300, 170))
                    window = number
                signal = monitor.update(frame)
                message = f"Wasserbewegung {monitor.last_score:.1f} · adaptive Schwelle {monitor.last_threshold:.1f} · " + ("lokale Bewegung" if signal else "kein lokales Bewegungssignal")
                cv2.rectangle(frame, (278, 148), (322, 192), (70, 220, 120), 2)
                result = (frame, message)
            except Exception as error:
                result = (None, str(error))
            try:
                events.put_nowait(result)
            except queue.Full:
                pass
            stop.wait(max(0.01, .125-(time.monotonic()-started)))

    worker = threading.Thread(target=work, daemon=True)
    worker.start()

    def poll():
        try:
            frame, message = events.get_nowait()
            status.set(message)
            if frame is not None:
                photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
                canvas.configure(image=photo)
                canvas.image = photo
        except queue.Empty:
            pass
        root.after(100, poll)

    def close():
        stop.set()
        if worker.is_alive():
            root.after(100, close)
        else:
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    root.after(100, poll)
    from AppKit import NSApplication
    NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    root.lift()
    root.update()
    root.mainloop()
