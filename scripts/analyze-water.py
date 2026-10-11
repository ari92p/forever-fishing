"""Evaluate real water as negative data; optional injected synthetic bite fixture."""
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fishing_bot.vision import BiteMonitor

path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "artifacts" / "live" / "water.avi"
capture = cv2.VideoCapture(str(path))
if not capture.isOpened():
    raise SystemExit("No water recording")
points = [(150, 100), (300, 170), (450, 250)]
monitors = None
triggers = [0, 0, 0]
scores = [[], [], []]
frames = 0
while True:
    ok, frame = capture.read()
    if not ok:
        break
    if monitors is None:
        monitors = [BiteMonitor(frame, point) for point in points]
    else:
        for i, monitor in enumerate(monitors):
            triggers[i] += int(monitor.update(frame))
            scores[i].append(monitor.last_score)
    frames += 1
capture.release()
report = {"recording": path.name, "frames": frames,
          "purpose": "negative real-water data; no real fishing bobber/bite in recording",
          "points": [{"point": point, "trigger_frames": triggers[i], "motion_p95": round(float(np.percentile(scores[i], 95)), 2)} for i, point in enumerate(points)],
          "inputs_sent": 0, "actual_catches_verified": 0}
output = path.with_name("water-analysis.json")
output.write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
if any(triggers):
    raise SystemExit("False triggers detected on negative recording")
