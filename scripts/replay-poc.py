"""Replay lossless PoC input frames with current vision, without game inputs."""
import argparse
import json
from pathlib import Path
import sys

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fishing_bot.vision import BiteMonitor, Detector
from fishing_bot.config import Config

parser = argparse.ArgumentParser()
parser.add_argument("runs", type=Path, nargs="+")
args = parser.parse_args()
profile = ROOT / "artifacts" / "live" / "poc-state"
config = Config.load(profile / "config.json")
references = [cv2.imread(str(p)) for p in sorted(profile.glob("bobber*.png"))]
detector = Detector(references, config.threshold, config.cork_detection)
for folder in args.runs:
    events = json.loads((folder / "poc-run.json").read_text())["events"]
    times = [json.loads(line)["t"] for line in (folder / "frames.jsonl").read_text().splitlines()]
    segments = []
    for j, event in enumerate(events):
        if event["kind"] == "watching":
            end = next((e for e in events[j+1:] if e["kind"] in ("catch", "missed")), None)
            if end is None:
                continue
            start = max(i for i, t in enumerate(times) if t <= event["t"])
            segments.append((start, end, event))
    monitors, hits = {}, {}
    capture = cv2.VideoCapture(str(folder / "poc-fishing.avi"))
    i = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        for start, end, event in segments:
            if i == start:
                monitors[start] = BiteMonitor(frame, (event["data"]["x"], event["data"]["y"]))
                hits[start] = None
            if start < i and times[i] <= end["t"] and hits[start] is None:
                if monitors[start].update(frame) and detector.track(frame, monitors[start].point) is not None:
                    hits[start] = round(times[i], 3)
        i += 1
    capture.release()
    print(json.dumps({"run": folder.name, "note": "Known development data; no new live catches proven", "casts": [
        {"cast": n, "recorded_event": end["kind"], "recorded_time": end["t"], "replayed_bite_time": hits[start]}
        for n, (start, end, _) in enumerate(segments, 1)
    ]}))
