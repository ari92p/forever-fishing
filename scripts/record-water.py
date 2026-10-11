"""Capture only the central water area of the existing game; no input or launch."""
import argparse
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fishing_bot.capture_mac import capture_window, game_windows

parser = argparse.ArgumentParser()
parser.add_argument("--seconds", type=float, default=15)
parser.add_argument("--fps", type=int, default=8)
parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "live" / "water.avi")
args = parser.parse_args()
windows = game_windows()
if len(windows) != 1:
    raise SystemExit("No unique game window")
number = windows[0]["kCGWindowNumber"]
initial = dict(windows[0]["kCGWindowBounds"])
args.output.parent.mkdir(parents=True, exist_ok=True)
writer = None
count = 0
durations = []
started = time.monotonic()
try:
    while time.monotonic()-started < args.seconds:
        frame_at = time.monotonic()
        current = game_windows()
        if len(current) != 1 or dict(current[0]["kCGWindowBounds"]) != initial:
            raise RuntimeError("Game window changed; capture stopped")
        frame = capture_window(number)
        h, w = frame.shape[:2]
        # Exclude chat, names, minimap, quests and action bars.
        crop = frame[int(h*.20):int(h*.65), int(w*.25):int(w*.70)]
        crop = cv2.resize(crop, (600, 340), interpolation=cv2.INTER_AREA)
        if writer is None:
            writer = cv2.VideoWriter(str(args.output), cv2.VideoWriter_fourcc(*"MJPG"), args.fps, (600, 340))
            if not writer.isOpened():
                raise RuntimeError("Cannot open video writer")
            cv2.imwrite(str(args.output.with_suffix(".png")), crop)
        writer.write(crop)
        count += 1
        durations.append(time.monotonic()-frame_at)
        time.sleep(max(0, 1/args.fps-(time.monotonic()-frame_at)))
finally:
    if writer:
        writer.release()
report = {"frames": count, "requested_seconds": args.seconds, "elapsed_seconds": round(time.monotonic()-started, 2),
          "capture_p95_ms": round(float(np.percentile(durations, 95))*1000, 2),
          "source": "existing WoW window, central water only", "inputs_sent": 0}
args.output.with_suffix(".json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
