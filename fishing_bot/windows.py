import ctypes
from ctypes import wintypes
import sys
import time

import mss
import numpy as np


class WindowsDesktop:
    def __init__(self, title):
        if sys.platform != "win32":
            raise RuntimeError("Live-Steuerung benötigt Windows 10/11.")
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.user.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        self.user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self.user.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        self.user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        self.user.IsIconic.argtypes = [wintypes.HWND]
        self.user.IsWindowVisible.argtypes = [wintypes.HWND]
        self.user.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self.user.GetAsyncKeyState.restype = ctypes.c_short
        self.user.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM), wintypes.LPARAM]
        self.user.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        self.title = title.lower()
        self.handle = self.find()
        self.initial = self.rect()
        self.closed = False
        self.capture = mss.mss()

    def find(self):
        found = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @callback_type
        def callback(handle, _):
            length = self.user.GetWindowTextLengthW(handle)
            title = ctypes.create_unicode_buffer(length + 1)
            self.user.GetWindowTextW(handle, title, length + 1)
            if self.title in title.value.lower() and self.user.IsWindowVisible(handle):
                found.append(handle)
            return True

        self.user.EnumWindows(callback, 0)
        if len(found) != 1:
            raise RuntimeError(f"{len(found)} passende Fenster. Bitte eindeutigen Fenstertitel wählen.")
        return found[0]

    def rect(self):
        rect = wintypes.RECT()
        point = wintypes.POINT(0, 0)
        if not self.user.GetClientRect(self.handle, ctypes.byref(rect)) or not self.user.ClientToScreen(self.handle, ctypes.byref(point)):
            raise RuntimeError("Spielfenster nicht erreichbar.")
        if rect.right < 100 or rect.bottom < 100:
            raise RuntimeError("Spielfenster zu klein oder geschlossen.")
        return point.x, point.y, rect.right, rect.bottom

    def check(self):
        if self.closed or self.user.GetAsyncKeyState(0x1B) & 0x8000:
            raise RuntimeError("Gestoppt mit Escape.")
        if self.user.IsIconic(self.handle) or self.user.GetForegroundWindow() != self.handle:
            raise RuntimeError("Gestoppt: Spielfenster nicht im Vordergrund.")
        if self.rect() != self.initial:
            raise RuntimeError("Gestoppt: Spielfenster verschoben oder Größe geändert.")

    def screenshot(self, region=None):
        self.check()
        x, y, w, h = self.initial
        if region:
            rx, ry, rw, rh = region
            x, y, w, h = x+int(w*rx), y+int(h*ry), int(w*rw), int(h*rh)
        frame = np.asarray(self.capture.grab({"left": x, "top": y, "width": w, "height": h}))[:, :, :3].copy()
        if frame.std() < 2:
            raise RuntimeError("Schwarzes/leeres Bild. Fenstermodus ohne HDR verwenden.")
        return frame

    def send(self, kind, code, flags):
        # INPUT must include the largest union member on both x86 and x64.
        ulong_ptr = ctypes.c_size_t

        class Mouse(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ulong_ptr)]

        class Keyboard(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ulong_ptr)]

        class Payload(ctypes.Union):
            _fields_ = [("mi", Mouse), ("ki", Keyboard)]

        class Input(ctypes.Structure):
            _anonymous_ = ("payload",)
            _fields_ = [("type", wintypes.DWORD), ("payload", Payload)]

        self.user.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int]
        event = Input(type=kind)
        if kind == 1:
            event.ki = Keyboard(wVk=code, dwFlags=flags)
        else:
            event.mi = Mouse(dwFlags=flags)
        if self.user.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) != 1:
            raise RuntimeError("Windows hat die Eingabe abgelehnt. Spiel und Tool mit gleichen Benutzerrechten starten.")

    def cast(self, key):
        self.check()
        from .feedback_windows import loot_lines
        self.loot_before = loot_lines(self.screenshot())
        self.check()
        key = key.upper()
        code = 0x70 + int(key[1:])-1 if key.startswith("F") and len(key) > 1 else ord(key)
        self.send(1, code, 0)
        try:
            time.sleep(0.06)
        finally:
            self.send(1, code, 2)

    def click(self, point, region):
        self.check()
        x, y, w, h = self.initial
        px = x + int(w*region[0]) + point[0]
        py = y + int(h*region[1]) + point[1]
        if not (x <= px < x+w and y <= py < y+h):
            raise RuntimeError("Klick außerhalb des Spielfensters verweigert.")
        if not self.user.SetCursorPos(px, py):
            raise RuntimeError("Mausbewegung fehlgeschlagen.")
        time.sleep(.12)
        self.check()
        self.send(0, 0, 0x0008)
        try:
            time.sleep(0.06)
        finally:
            self.send(0, 0, 0x0010)

    def assess_catch(self):
        from .feedback_windows import classify
        for attempt in range(2):
            self.check()
            result = classify(self.screenshot(), self.loot_before)
            if result["outcome"] != "unverified" or attempt == 1:
                return result
            time.sleep(.6)

    def close(self):
        self.closed = True
        self.capture.close()
