"""Open, render and close our own GUI; never touches the game."""
import os
from pathlib import Path
import sys
import tkinter as tk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["FISHING_DATA_DIR"] = str(ROOT / "artifacts" / "gui-data")
from fishing_bot.app import App

root = tk.Tk()
app = App(root)
from AppKit import NSApplication
NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
root.lift()
root.update()


def check():
    root.update_idletasks()
    if root.winfo_width() < 600:
        raise RuntimeError("GUI unexpectedly small")
    import Quartz as Q
    from AppKit import NSBitmapImageRep, NSPNGFileType
    windows = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, 0) or []
    matches = [w for w in windows if "Forever Fishing" in str(w.get("kCGWindowName", ""))]
    if matches and Q.CGPreflightScreenCaptureAccess():
        image = Q.CGWindowListCreateImage(Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, matches[0]["kCGWindowNumber"], Q.kCGWindowImageBoundsIgnoreFraming)
        if image is not None:
            rep = NSBitmapImageRep.alloc().initWithCGImage_(image)
            rep.representationUsingType_properties_(NSPNGFileType, {}).writeToFile_atomically_(str(ROOT / "artifacts" / "gui-preview.png"), True)
    print("GUI_SMOKE_PASS", root.winfo_width(), root.winfo_height(), flush=True)
    root.destroy()

root.after(2000, check)
root.mainloop()
