"""Offline sensitivity check on known real bite clips; no game inputs."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fishing_bot.vision import BiteMonitor


def transform(frame, gains):
    return np.clip(frame.astype(np.float32) * gains, 0, 255).astype(np.uint8)


conditions = {
    "brightness_55_percent": (.55, .55, .55),
    "brightness_75_percent": (.75, .75, .75),
    "original": (1., 1., 1.),
    "brightness_125_percent": (1.25, 1.25, 1.25),
    "brightness_150_percent": (1.5, 1.5, 1.5),
    "warm_tint": (.8, 1., 1.1),
    "cool_tint": (1.1, 1., .8),
}
results = []
for name, expected in (("cork-six-pixel-bite", 16), ("cork-seven-pixel-bite", 16),
                       ("cork-color-lost-bite", 18)):
    with np.load(ROOT / "tests" / "fixtures" / (name + ".npz")) as clip:
        frames, point = clip["frames"], tuple(clip["point"])
    for condition, gains in conditions.items():
        altered = [transform(frame, gains) for frame in frames]
        monitor = BiteMonitor(altered[0], point)
        hits = [i for i, frame in enumerate(altered[1:], 1) if monitor.update(frame)]
        results.append({"clip": name, "condition": condition,
                        "expected_first_bite_frame": expected,
                        "first_trigger_frame": hits[0] if hits else None,
                        "early_trigger": any(i < expected for i in hits),
                        "detected_at_annotated_frame": expected in hits})
report = {"scope": "Known development clips, transformed offline. Bite detection only; not live catches or new waters.",
          "checks": results}
destination = ROOT / "artifacts" / "lighting-check.json"
destination.parent.mkdir(exist_ok=True)
destination.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
