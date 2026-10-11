"""Read-only client inventory. Never starts the game or records credentials."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import Quartz as Q
from fishing_bot.macos import permissions

parser = argparse.ArgumentParser()
parser.add_argument("--capture", type=Path, help="Optional screenshot of an existing WoW window only")
args = parser.parse_args()
screen, inputs = permissions()
windows = [w for w in (Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, 0) or [])
           if ("warcraft" in str(w.get("kCGWindowName", "")).lower() or str(w.get("kCGWindowOwnerName", "")).lower() == "wow")
           and w.get("kCGWindowLayer") == 0 and w["kCGWindowBounds"]["Height"] > 100]
print(json.dumps({"screen_permission": screen, "input_permission": inputs,
                  "windows": [{"owner": w.get("kCGWindowOwnerName"), "title": w.get("kCGWindowName"), "id": w["kCGWindowNumber"], "bounds": dict(w["kCGWindowBounds"])} for w in windows]}, indent=2))
if args.capture:
    if not screen or len(windows) != 1:
        raise SystemExit("No unambiguous accessible WoW window; no screenshot taken.")
    image = Q.CGWindowListCreateImage(Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, windows[0]["kCGWindowNumber"], Q.kCGWindowImageBoundsIgnoreFraming)
    if image is None:
        raise SystemExit("macOS refused window screenshot.")
    from AppKit import NSBitmapImageRep, NSPNGFileType
    args.capture.parent.mkdir(parents=True, exist_ok=True)
    rep = NSBitmapImageRep.alloc().initWithCGImage_(image)
    rep.representationUsingType_properties_(NSPNGFileType, {}).writeToFile_atomically_(str(args.capture.resolve()), True)
    print("Screenshot saved:", args.capture.resolve())
