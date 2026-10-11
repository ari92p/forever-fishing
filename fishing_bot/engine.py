import time
from dataclasses import asdict, dataclass

from .vision import BiteMonitor, Detector


@dataclass
class Stats:
    casts: int = 0
    catch_attempts: int = 0
    confirmed_catches: int = 0
    escaped: int = 0
    false_bites: int = 0
    missed: int = 0
    consecutive_failures: int = 0


class Engine:
    def __init__(self, desktop, config, template, stop, emit, clock=time.monotonic, sleep=time.sleep, learner=None):
        config.validate()
        self.desktop, self.config, self.stop, self.emit = desktop, config, stop, emit
        self.detector = Detector(template, config.threshold, config.cork_detection)
        self.clock, self.sleep = clock, sleep
        self.stats = Stats()
        self.learner = learner
        self.references = template if isinstance(template, list) else [template]

    def wait(self, duration):
        until = self.clock() + duration
        while self.clock() < until:
            if self.stop.is_set():
                return False
            self.desktop.check()
            self.sleep(max(0.0, min(0.05, until-self.clock())))
        return not self.stop.is_set()

    def run(self, max_cycles=None):
        self.emit("running", "Angeln läuft. Escape stoppt sofort.")
        while not self.stop.is_set() and (max_cycles is None or self.stats.casts < max_cycles):
            before = self.desktop.screenshot(self.config.region)
            if self.stop.is_set():
                break
            tuning = None
            if self.learner is not None:
                tuning = self.learner.begin(before, self.config.threshold)
                self.detector = Detector(self.references + tuning["references"], tuning["threshold"], self.config.cork_detection)
                self.emit("learning", {k: v for k, v in tuning.items() if k != "references"})
            if self.config.cast_command and hasattr(self.desktop, "cast_spell"):
                self.desktop.cast_spell(self.config.cast_command)
            else:
                self.desktop.cast(self.config.cast_key)
            self.stats.casts += 1
            cast_at = self.clock()
            self.emit("casting", asdict(self.stats))
            if not self.wait(self.config.cast_settle):
                break
            deadline = self.clock() + self.config.find_timeout
            stable = 0
            last = None
            match = None
            while self.clock() < deadline and not self.stop.is_set():
                frame = self.desktop.screenshot(self.config.region)
                candidate = self.detector.find(frame, before)
                if candidate and last and abs(candidate.x-last.x) < 12 and abs(candidate.y-last.y) < 12:
                    stable += 1
                else:
                    stable = 0
                last = candidate
                if stable >= 2:
                    match = candidate
                    break
                if not self.wait(1/self.config.fps):
                    break
            caught = False
            if match and not self.stop.is_set():
                monitor = BiteMonitor(frame, (match.x, match.y), motion_gain=tuning["motion_gain"] if tuning else 1.)
                x, y = match.x, match.y
                reference = frame[max(0, y-22):y+23, max(0, x-22):x+23].copy()
                self.emit("watching", {"x": match.x, "y": match.y, "confidence": round(match.score, 3)})
                next_frame = self.clock()
                while self.clock()-cast_at < self.config.bite_timeout and not self.stop.is_set():
                    if not self.wait(max(0, next_frame-self.clock())):
                        break
                    frame = self.desktop.screenshot(self.config.region)
                    # When processing exceeds the frame budget, discard the
                    # scheduling backlog rather than accumulating extra sleeps.
                    next_frame = max(next_frame + 1/self.config.fps, self.clock())
                    if monitor.update(frame):
                        if self.stop.is_set():
                            break
                        tracked = self.detector.track(frame, (match.x, match.y))
                        if tracked is None:
                            self.emit("uncertain", "Bissbewegung ohne sicheren Schwimmer: kein Klick.")
                            continue
                        self.desktop.click((tracked.x, tracked.y), self.config.region)
                        self.stats.catch_attempts += 1
                        prior_failures = self.stats.consecutive_failures
                        self.stats.consecutive_failures = 0
                        caught = True
                        self.emit("catch", {**asdict(self.stats), "x": tracked.x, "y": tracked.y, "motion": round(monitor.last_score, 2), "adaptive_threshold": round(monitor.last_threshold, 2)})
                        if hasattr(self.desktop, "assess_catch") and self.wait(.8):
                            result = self.desktop.assess_catch()
                            if result["outcome"] == "confirmed":
                                self.stats.confirmed_catches += 1
                            elif result["outcome"] == "escaped":
                                self.stats.escaped += 1
                            elif result["outcome"] == "false_bite":
                                self.stats.false_bites += 1
                                self.stats.consecutive_failures = prior_failures+1
                            self.emit("result", {**asdict(self.stats), **result})
                            if self.learner is not None:
                                self.learner.finish(result["outcome"], reference)
                            if self.stats.consecutive_failures >= self.config.max_failures:
                                raise RuntimeError("Zu viele Einholversuche ohne aktiven Biss. Automatisch gestoppt.")
                        self.wait(self.config.loot_wait)
                        break
            if self.stop.is_set():
                break
            if not caught:
                if self.learner is not None:
                    self.learner.finish("missed")
                self.stats.missed += 1
                self.stats.consecutive_failures += 1
                self.emit("missed", asdict(self.stats))
                if self.stats.consecutive_failures >= self.config.max_failures:
                    raise RuntimeError("Zu viele Würfe ohne erkannten Biss. Automatisch gestoppt.")
                # Let the old channel expire before taking a new pre-cast frame.
                self.wait(max(0.1, self.config.bite_timeout-(self.clock()-cast_at)+0.5))
        self.emit("stopped", asdict(self.stats))
