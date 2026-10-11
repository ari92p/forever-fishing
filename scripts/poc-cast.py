"""One guarded fishing cast on the existing Mac client; never launches the game."""
from pathlib import Path
import subprocess
import sys
import time

import AppKit
import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fishing_bot.macos import MacDesktop

desktop = MacDesktop("World of Warcraft")
try:
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(desktop.pid)
    app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
    time.sleep(.7)
    if AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() != desktop.pid:
        script = f'tell application "System Events" to set frontmost of first process whose unix id is {desktop.pid} to true'
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
        if result.returncode:
            raise RuntimeError("macOS refused game focus: " + result.stderr.strip())
        time.sleep(.5)
    desktop.check()
    folder = ROOT / "artifacts" / "live"
    folder.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(folder / "cast-before.png"), desktop.screenshot())
    desktop.cast_spell("/cast Angeln")
    time.sleep(2.8)
    cv2.imwrite(str(folder / "cast-after.png"), desktop.screenshot())
    print("ONE_CAST_SENT; before and after screenshots saved", flush=True)
finally:
    desktop.close()
