"""Visible result classification shared by native OCR adapters."""
from collections import Counter
import cv2
import numpy as np


def loot_lines(frame, recognize):
    h, w = frame.shape[:2]
    texts = recognize(frame[int(h*.69):int(h*.89), :int(w*.31)])
    return [line for line in texts if "beute" in line.lower() or "fertigkeit" in line.lower()]


def classify(frame, before, recognize):
    h, w = frame.shape[:2]
    warning_image = frame[int(h*.13):int(h*.20), int(w*.40):int(w*.66)]
    hsv = cv2.cvtColor(warning_image, cv2.COLOR_BGR2HSV)
    yellow = cv2.inRange(hsv, np.array([20, 70, 100]), np.array([38, 255, 255]))
    warnings = recognize(cv2.bitwise_not(yellow))
    normalized = " ".join(warnings).lower()
    compact = "".join(char for char in normalized if char.isalpha())
    if "keinfisch" in compact or ("kein" in compact and "angeb" in compact):
        return {"outcome": "false_bite", "evidence": warnings}
    if "entkomm" in normalized:
        return {"outcome": "escaped", "evidence": [line for line in warnings if "entkomm" in line.lower()]}
    after = loot_lines(frame, recognize)
    old_counts = Counter(line.casefold().strip() for line in before)
    new = []
    for line in after:
        key = line.casefold().strip()
        if old_counts[key]:
            old_counts[key] -= 1
        else:
            new.append(line)
    if any("beute" in line.lower() for line in new):
        return {"outcome": "confirmed", "evidence": new}
    return {"outcome": "unverified", "evidence": []}
