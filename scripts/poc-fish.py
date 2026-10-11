"""Bounded live Mac proof of concept using an already calibrated bobber."""
import argparse
from dataclasses import asdict
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

import cv2

SOURCE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE_ROOT))
ROOT = Path(os.environ.get("FISHING_ROOT", SOURCE_ROOT))
from fishing_bot.config import Config
from fishing_bot.engine import Engine
from fishing_bot.macos import MacDesktop
from fishing_bot.feedback_mac import classify, loot_lines
from fishing_bot.capture_mac import capture_window
from fishing_bot.learning import Learner

parser = argparse.ArgumentParser()
parser.add_argument("--cycles", type=int, default=5, help="0 = bis Escape/Fokusverlust")
args = parser.parse_args()
if args.cycles < 0:
    parser.error("cycles muss mindestens 0 sein")
base = ROOT / "artifacts" / "live"
folder = base / datetime.now().strftime("run-%Y%m%d-%H%M%S")
folder.mkdir(parents=True, exist_ok=True)
print("RUN_DIRECTORY", str(folder), flush=True)
profile = base / "poc-state"
run_profile = folder / "profile"
run_profile.mkdir()
for path in profile.iterdir():
    if path.suffix in (".json", ".png"):
        shutil.copy2(path, run_profile / path.name)
config = Config.load(profile / "config.json")
template = [cv2.imread(str(p)) for p in sorted(profile.glob("bobber*.png"))]


class SpellDesktop(MacDesktop):
    def screenshot(self, region=None):
        frame = super().screenshot(region)
        if region and hasattr(self, "video"):
            self.video.write(frame)
            self.frame_log.write(json.dumps({"frame": self.frame_count, "t": round(time.monotonic()-started, 3)}) + "\n")
            self.frame_count += 1
        return frame

    def cast(self, key):
        self.cast_spell("/cast Angeln")

    def cast_spell(self, command="/cast Angeln"):
        self.check()
        self.loot_before = loot_lines(capture_window(self.window))
        super().cast_spell(command)

    def assess_catch(self):
        for attempt in range(2):
            self.check()
            frame = capture_window(self.window)
            if args.cycles:
                cv2.imwrite(str(folder / f"result-{len(events):03d}.png"), frame)
            result = classify(frame, self.loot_before)
            if result["outcome"] != "unverified" or attempt == 1:
                return result
            time.sleep(.6)


desktop = SpellDesktop(config.title)
calibration = json.loads((profile / "calibration.json").read_text())
if tuple(calibration["size"]) != desktop.initial[2:]:
    desktop.close()
    raise RuntimeError("Spielfenstergröße passt nicht zum vorbereiteten Profil; keine Eingabe gesendet.")
if args.cycles:
    desktop.video = cv2.VideoWriter(str(folder / "poc-fishing.avi"), cv2.VideoWriter_fourcc(*"FFV1"), config.fps, (int(desktop.initial[2]*config.region[2]), int(desktop.initial[3]*config.region[3])))
    if not desktop.video.isOpened():
        desktop.close()
        raise RuntimeError("Lossless diagnostic video could not be opened")
    desktop.frame_log = (folder / "frames.jsonl").open("w")
    desktop.frame_count = 0
stop = threading.Event()
events = []
started = time.monotonic()


def emit(kind, data):
    event = {"t": round(time.monotonic()-started, 2), "kind": kind, "data": data}
    events.append(event)
    if not args.cycles and len(events) > 500:
        del events[0]
    print(json.dumps(event, ensure_ascii=False), flush=True)
    if args.cycles and kind in ("watching", "catch", "missed"):
        cv2.imwrite(str(folder / f"poc-{len(events):03d}-{kind}.png"), desktop.screenshot())


engine = Engine(desktop, config, template, stop, emit, learner=Learner(profile / "learning"))
try:
    desktop.focus()
    engine.run(max_cycles=args.cycles or None)
    time.sleep(.3)
    cv2.imwrite(str(folder / "poc-final.png"), desktop.screenshot())
finally:
    (folder / "poc-run.json").write_text(json.dumps({"stats": asdict(engine.stats), "events": events}, indent=2, ensure_ascii=False))
    if hasattr(desktop, "video"):
        desktop.video.release()
        desktop.frame_log.close()
    desktop.close()
