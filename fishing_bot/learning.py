"""Persistent, bounded feedback tuning. Unknown outcomes never become rewards."""
import json
from pathlib import Path

import cv2
import numpy as np

from .config import atomic_json


class Learner:
    ARMS = ((0., 1.), (-.02, .9), (.02, 1.1))

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "learning.json"
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {"version": 1, "scenes": {}}
        if self.state.get("version") != 1 or not isinstance(self.state.get("scenes"), dict):
            raise ValueError("Ungültiger Lernspeicher. Keine Eingaben gesendet.")
        self.current = None

    def begin(self, frame, base_threshold):
        # Appearance buckets deliberately describe pixels, not a named game zone.
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        hue, _, value = np.median(hsv.reshape(-1, 3), axis=0)
        key = f"{frame.shape[1]}x{frame.shape[0]}-h{int(hue)//30}-v{int(value)//48}"
        scenes = self.state["scenes"]
        if key not in scenes:
            if len(scenes) >= 24:
                del scenes[next(iter(scenes))]
            scenes[key] = {"visits": 0, "cooldown": 0,
                           "arms": [{"visits": 0, "rewards": []} for _ in self.ARMS], "templates": []}
        scene = scenes[key]
        arms = scene["arms"]
        if scene["cooldown"]:
            index = 0
            scene["cooldown"] -= 1
        elif min(a["visits"] for a in arms) < 3 or scene["visits"] % 7 == 0:
            index = min(range(3), key=lambda i: arms[i]["visits"])
        else:
            # Prefer the baseline on ties and arms with no reliable results.
            index = max(range(3), key=lambda i: np.mean(arms[i]["rewards"]) if arms[i]["rewards"] else -1)
        delta, gain = self.ARMS[index]
        self.current = key, index
        refs = [cv2.imread(str(self.folder / p)) for p in scene["templates"]]
        return {"scene": key, "arm": index,
                "threshold": float(np.clip(base_threshold + delta, .68, .95)),
                "motion_gain": gain, "references": [r for r in refs if r is not None]}

    def finish(self, outcome, template=None):
        if self.current is None:
            return
        key, index = self.current
        scene = self.state["scenes"][key]
        arm = scene["arms"][index]
        arm["visits"] += 1
        scene["visits"] += 1
        # Escapes can be caused by game mechanics; they are not detector failures.
        reward = {"confirmed": 1, "false_bite": 0, "missed": 0}.get(outcome)
        if reward is not None:
            arm["rewards"] = (arm["rewards"] + [reward])[-20:]
        if outcome == "false_bite":
            scene["cooldown"] = 2
        if outcome == "confirmed" and template is not None and min(template.shape[:2]) >= 8:
            # Only verified catches may contribute new visual references.
            # Fixed slots bound disk use even when appearance buckets are evicted.
            slot = self.state.get("template_slot", 0) % 24
            name = f"learned-{slot:02d}.png"
            self.state["template_slot"] = slot + 1
            for other in self.state["scenes"].values():
                other["templates"] = [p for p in other["templates"] if p != name]
            if cv2.imwrite(str(self.folder / name), template):
                scene["templates"] = (scene["templates"] + [name])[-4:]
        atomic_json(self.path, self.state)
        self.current = None
