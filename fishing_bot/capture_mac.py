"""Window-only read-only capture, independent of foreground app and input rights."""
import Quartz as Q
import cv2
import numpy as np


def game_windows(title="World of Warcraft"):
    return [w for w in (Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, 0) or [])
            if title.lower() in str(w.get("kCGWindowName", "")).lower()
            and w.get("kCGWindowLayer") == 0 and w["kCGWindowBounds"]["Height"] > 100]


def capture_window(number):
    if not Q.CGPreflightScreenCaptureAccess():
        raise RuntimeError("Bildschirmaufnahme nicht erlaubt.")
    image = Q.CGWindowListCreateImage(Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, number, Q.kCGWindowImageBoundsIgnoreFraming)
    if image is None:
        raise RuntimeError("Fensteraufnahme fehlgeschlagen.")
    width, height = Q.CGImageGetWidth(image), Q.CGImageGetHeight(image)
    stride = Q.CGImageGetBytesPerRow(image)
    bits = Q.CGImageGetBitsPerPixel(image)
    if bits != 32:
        raise RuntimeError(f"Unbekanntes Pixelformat: {bits}")
    raw = Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(image))
    rows = np.frombuffer(raw, dtype=np.uint8).reshape(height, stride)
    # Quartz's default little-endian premultiplied first format is BGRA.
    return rows[:, :width*4].reshape(height, width, 4)[:, :, :3].copy()
