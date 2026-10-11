import ctypes
import subprocess
import time

import AppKit
import Quartz as Q
import cv2
import mss
import numpy as np
import objc


KEYS = {"A": 0, "S": 1, "D": 2, "F": 3, "H": 4, "G": 5, "Z": 6, "X": 7, "C": 8, "V": 9,
        "B": 11, "Q": 12, "W": 13, "E": 14, "R": 15, "Y": 16, "T": 17, "1": 18, "2": 19,
        "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29, "O": 31,
        "U": 32, "I": 34, "P": 35, "L": 37, "J": 38, "K": 40, "N": 45, "M": 46,
        "F1": 122, "F2": 120, "F3": 99, "F4": 118, "F5": 96, "F6": 97, "F7": 98,
        "F8": 100, "F9": 101, "F10": 109, "F11": 103, "F12": 111}


def permissions():
    library = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    library.AXIsProcessTrusted.restype = ctypes.c_bool
    return bool(Q.CGPreflightScreenCaptureAccess()), library.AXIsProcessTrusted()


def request_permissions():
    """Ask macOS to list this app; only the user can grant these permissions."""
    screen, inputs = permissions()
    if not screen:
        Q.CGRequestScreenCaptureAccess()
    if not inputs:
        library = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        key_pointer = ctypes.c_void_p.in_dll(library, "kAXTrustedCheckOptionPrompt").value
        key = objc.objc_object(c_void_p=key_pointer)
        options = AppKit.NSDictionary.dictionaryWithObject_forKey_(True, key)
        request = library.AXIsProcessTrustedWithOptions
        request.argtypes = [ctypes.c_void_p]
        request.restype = ctypes.c_bool
        request(objc.pyobjc_id(options))
    return permissions()


class MacDesktop:
    def __init__(self, title, input_required=True):
        screen, inputs = permissions()
        if not screen:
            raise RuntimeError("macOS: Bildschirmaufnahme für die startende App freigeben.")
        if input_required and not inputs:
            raise RuntimeError("macOS: Bedienungshilfen für die startende App freigeben.")
        candidates = [w for w in (Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, 0) or [])
                      if title.lower() in (str(w.get("kCGWindowName", "")) + " " + str(w.get("kCGWindowOwnerName", ""))).lower()
                      and w.get("kCGWindowLayer") == 0]
        if len(candidates) != 1:
            raise RuntimeError(f"{len(candidates)} passende Spielfenster. Eindeutigen Titel wählen.")
        self.window = candidates[0]["kCGWindowNumber"]
        self.pid = candidates[0]["kCGWindowOwnerPID"]
        self.initial = self.rect()
        self.capture = mss.mss()
        self.closed = False
        self.input_allowed = inputs

    def rect(self):
        windows = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionIncludingWindow, self.window) or []
        matches = [w for w in windows if w["kCGWindowNumber"] == self.window]
        if not matches:
            raise RuntimeError("Spielfenster geschlossen.")
        b = matches[0]["kCGWindowBounds"]
        return tuple(int(b[k]) for k in ("X", "Y", "Width", "Height"))

    def check(self):
        if self.closed or Q.CGEventSourceKeyState(Q.kCGEventSourceStateCombinedSessionState, 53):
            raise RuntimeError("Gestoppt mit Escape.")
        front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is None or front.processIdentifier() != self.pid:
            raise RuntimeError("Gestoppt: Spielfenster nicht im Vordergrund.")
        if self.rect() != self.initial:
            raise RuntimeError("Gestoppt: Spielfenster verändert.")

    def screenshot(self, region=None):
        self.check()
        x, y, w, h = self.initial
        if region:
            rx, ry, rw, rh = region
            x, y, w, h = x+int(w*rx), y+int(h*ry), int(w*rw), int(h*rh)
        frame = np.asarray(self.capture.grab({"left": x, "top": y, "width": w, "height": h}))[:, :, :3].copy()
        # Retina capture pixels are mapped back to logical cursor coordinates.
        frame = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
        if frame.std() < 2:
            raise RuntimeError("Schwarzes/leeres Bildschirmbild.")
        return frame

    def cast(self, key):
        if not self.input_allowed:
            raise RuntimeError("Bedienungshilfen fehlen; keine Eingaben gesendet.")
        self.check()
        code = KEYS[key.upper()]
        Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateKeyboardEvent(None, code, True))
        try:
            time.sleep(0.06)
        finally:
            Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateKeyboardEvent(None, code, False))

    def focus(self):
        app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(self.pid)
        for _ in range(3):
            app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps | AppKit.NSApplicationActivateAllWindows)
            time.sleep(.6)
            if AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() == self.pid:
                self.check()
                return
            script = f'tell application "System Events" to set frontmost of first process whose unix id is {self.pid} to true'
            result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
            if result.returncode:
                raise RuntimeError("macOS hat Spielfokus verweigert: " + result.stderr.strip())
            time.sleep(.4)
            if AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() == self.pid:
                self.check()
                return
        self.check()

    def cast_spell(self, command="/cast Angeln"):
        """PoC cast without editing the user's action bars; commands are whitelisted."""
        if command not in ("/cast Angeln", "/cast Fishing"):
            raise ValueError("Nicht zugelassener Zauberbefehl.")
        if not self.input_allowed:
            raise RuntimeError("Bedienungshilfen fehlen; keine Eingaben gesendet.")
        self.check()
        def enter():
            Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateKeyboardEvent(None, 36, True))
            try:
                time.sleep(.08)
            finally:
                Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateKeyboardEvent(None, 36, False))

        enter()
        time.sleep(.1)
        self.check()
        for down in (True, False):
            event = Q.CGEventCreateKeyboardEvent(None, 0, down)
            Q.CGEventKeyboardSetUnicodeString(event, len(command), command)
            Q.CGEventPost(Q.kCGHIDEventTap, event)
            time.sleep(.06)
        time.sleep(.1)
        self.check()
        enter()

    def click(self, point, region):
        if not self.input_allowed:
            raise RuntimeError("Bedienungshilfen fehlen; keine Eingaben gesendet.")
        self.check()
        x, y, w, h = self.initial
        pos = (x+int(w*region[0])+point[0], y+int(h*region[1])+point[1])
        if not (x <= pos[0] < x+w and y <= pos[1] < y+h):
            raise RuntimeError("Klick außerhalb des Spielfensters verweigert.")
        Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateMouseEvent(None, Q.kCGEventMouseMoved, pos, Q.kCGMouseButtonRight))
        # Let the game update its hovered world object before pressing the button.
        time.sleep(.12)
        self.check()
        event = Q.CGEventCreateMouseEvent(None, Q.kCGEventRightMouseDown, pos, Q.kCGMouseButtonRight)
        Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventClickState, 1)
        Q.CGEventPost(Q.kCGHIDEventTap, event)
        try:
            time.sleep(0.06)
        finally:
            event = Q.CGEventCreateMouseEvent(None, Q.kCGEventRightMouseUp, pos, Q.kCGMouseButtonRight)
            Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventClickState, 1)
            Q.CGEventPost(Q.kCGHIDEventTap, event)

    def close(self):
        self.closed = True
        self.capture.close()
