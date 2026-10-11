from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Match:
    x: int
    y: int
    score: float
    novelty: float


class Detector:
    """Normalized multi-scale matching, gated by pre-cast absence."""

    def __init__(self, template, threshold=0.78, cork_detection=False):
        references = template if isinstance(template, list) else [template]
        self.templates = []
        for reference in references:
            self.add_reference(reference)
        self.threshold = threshold
        self.cork_detection = cork_detection

    @staticmethod
    def cork_mask(frame):
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([7, 60, 70]), np.array([24, 235, 255]))
        return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    def corks(self, frame, before=None):
        mask = self.cork_mask(frame)
        if before is not None:
            prior = cv2.dilate(self.cork_mask(before), np.ones((31, 31), np.uint8))
            mask[prior > 0] = 0
        count, _, stats, centers = cv2.connectedComponentsWithStats(mask)
        return [Match(int(centers[i][0]), int(centers[i][1]), .7, 1.0)
                for i in range(1, count)
                if 20 <= stats[i, cv2.CC_STAT_AREA] <= 900
                and 4 <= stats[i, cv2.CC_STAT_WIDTH] <= 30
                and 6 <= stats[i, cv2.CC_STAT_HEIGHT] <= 40]

    def add_reference(self, template):
        if template is None or min(template.shape[:2]) < 8:
            raise ValueError("Schwimmer-Vorlage fehlt oder ist zu klein.")
        gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
        if gray.std() < 8:
            raise ValueError("Vorlage enthält zu wenig Struktur. Schwimmer eng markieren.")
        for scale in (0.8, 1.0, 1.2):
            self.templates.append(cv2.resize(gray, None, fx=scale, fy=scale))

    def track(self, frame, point, radius=35):
        x, y = point
        left, top = max(0, x-radius), max(0, y-radius)
        patch = frame[top:y+radius+1, left:x+radius+1]
        gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
        best = None
        for template in self.templates:
            h, w = template.shape
            if h > gray.shape[0] or w > gray.shape[1]:
                continue
            scores = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
            yy, xx = np.indices(scores.shape)
            valid = (np.abs(left+xx+w//2-x) <= 14) & (top+yy+h//2 >= y-8) & (top+yy+h//2 <= y+30)
            scores[~valid] = -1
            _, score, _, (px, py) = cv2.minMaxLoc(scores)
            if score >= self.threshold and (best is None or score > best.score):
                best = Match(left+px+w//2, top+py+h//2, score, 0)
        if best is not None:
            return best
        if self.cork_detection:
            corks = [c for c in self.corks(patch) if abs(left+c.x-x) <= 14 and y-8 <= top+c.y <= y+30]
            corks.sort(key=lambda c: np.hypot(left+c.x-x, top+c.y-y))
            distances = [np.hypot(left+c.x-x, top+c.y-y) for c in corks]
            # Bites primarily move downward. Reject sideways water reflections;
            # a normal visible bobber has already been matched above.
            if corks and distances[0] <= radius and (len(corks) == 1 or distances[1]-distances[0] >= 8):
                cork = corks[0]
                return Match(left+cork.x, top+cork.y, cork.score, 0)
        return best

    def find(self, frame, before):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        old = cv2.cvtColor(before, cv2.COLOR_BGR2GRAY)
        candidates = []
        for template in self.templates:
            h, w = template.shape
            if h > gray.shape[0] or w > gray.shape[1]:
                continue
            scores = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
            prior = cv2.matchTemplate(old, template, cv2.TM_CCOEFF_NORMED)
            for _ in range(12):
                _, score, _, (x, y) = cv2.minMaxLoc(scores)
                if score < self.threshold:
                    break
                novelty = score - float(prior[y, x])
                # Static foreign bobbers and UI objects were already present.
                if novelty > 0.18 and prior[y, x] < self.threshold:
                    match = Match(x + w // 2, y + h // 2, score, novelty)
                    if not any(np.hypot(match.x - c.x, match.y - c.y) < max(w, h) for c in candidates):
                        candidates.append(match)
                scores[max(0, y-h//2):y+h//2+1, max(0, x-w//2):x+w//2+1] = -1
        candidates.sort(key=lambda c: c.score, reverse=True)
        if not candidates and self.cork_detection:
            candidates = self.corks(frame, before)
        # Never guess between two plausible newly appearing bobbers.
        if len(candidates) != 1:
            return None
        return candidates[0]


class BiteMonitor:
    """Robust local motion against same-frame background motion and exposure."""

    def __init__(self, frame, point, warmup=12, cork_only=False, motion_gain=1.0):
        self.point = point
        self.previous = self.gray(frame)
        self.history = deque(maxlen=180)
        self.warmup = warmup
        self.pending = 0
        self.last_threshold = 0.0
        self.last_score = 0.0
        self.vertical_history = deque(maxlen=180)
        self.dunk_pending = 0
        self.cork_only = cork_only
        self.motion_gain = float(np.clip(motion_gain, .9, 1.1))

    @staticmethod
    def gray(frame):
        return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)

    def update(self, frame):
        gray = self.gray(frame)
        if gray.shape != self.previous.shape:
            raise ValueError("Bildgröße hat sich geändert.")
        x, y = self.point
        height, width = gray.shape
        # Keep the motion statistic concentrated on the small distant bobber.
        # In a larger patch, water dominated the percentile and hid real bites.
        left, right = max(0, x-15), min(width, x+16)
        top, bottom = max(0, y-15), min(height, y+16)
        delta = gray - self.previous
        # A uniform light shift is removed before estimating movement.
        shift = float(np.median(delta))
        residual = np.abs(delta - shift)
        mask = np.ones(gray.shape, dtype=bool)
        mask[max(0, y-45):min(height, y+46), max(0, x-45):min(width, x+46)] = False
        background = float(np.percentile(residual[mask], 90)) if mask.any() else 0.0
        local = float(np.percentile(residual[top:bottom, left:right], 95))
        score = max(0.0, local - background)
        cork_left, cork_top = max(0, x-35), max(0, y-35)
        cork = Detector.cork_mask(frame[cork_top:min(height, y+36), cork_left:min(width, x+36)])
        count, labels, stats, centers = cv2.connectedComponentsWithStats(cork)
        pieces = [i for i in range(1, count) if 20 <= stats[i, cv2.CC_STAT_AREA] <= 900
                  and 4 <= stats[i, cv2.CC_STAT_WIDTH] <= 30 and 6 <= stats[i, cv2.CC_STAT_HEIGHT] <= 40
                  and abs(centers[i][0]-(x-cork_left)) <= 14]
        if pieces:
            piece = min(pieces, key=lambda i: np.hypot(centers[i][0]-(x-cork_left), centers[i][1]-(y-cork_top)))
            rows, _ = np.where(labels == piece)
            vertical = float(np.median(rows))
        else:
            vertical = None
        self.previous = gray
        self.last_score = score
        if len(self.history) < self.warmup:
            self.history.append(score)
            if vertical is not None:
                self.vertical_history.append(vertical)
            return False
        center = float(np.median(self.history))
        mad = float(np.median(np.abs(np.asarray(self.history) - center)))
        self.last_threshold = max(14.0, (center + 7 * max(mad * 1.4826, 1.5)) * self.motion_gain)
        # Exclude scene-wide motion and sudden extreme exposure jumps.
        if background > 25 or abs(shift) > 45:
            self.pending = 0
            self.dunk_pending = 0
            return False
        # Some graphics settings show a clear bobber dip with little white splash.
        dunk = False
        strong_dunk = False
        if vertical is not None and len(self.vertical_history) >= self.warmup:
            median_y = float(np.median(self.vertical_history))
            mad_y = float(np.median(np.abs(np.asarray(self.vertical_history)-median_y)))
            dunk = vertical-median_y > max(5.0, 4*max(mad_y, .5))
            # Short real bites may last a single captured frame. Require both
            # substantial displacement and independently measured local motion.
            short_bite_motion = max(5.0, center + 4*max(mad*1.4826, .5))
            strong_dunk = vertical-median_y >= max(5.0, 4*max(mad_y, .5)) and score >= short_bite_motion
        self.dunk_pending = self.dunk_pending+1 if dunk else 0
        if vertical is not None and not dunk:
            self.vertical_history.append(vertical)
        if score > self.last_threshold:
            self.pending += 1
        else:
            self.pending = 0
            self.history.append(score)
        return (not self.cork_only and self.pending >= 2) or self.dunk_pending >= 2 or strong_dunk
