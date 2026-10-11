"""Frozen Windows package check; never locates a game or sends input."""
import json
from pathlib import Path
import tempfile
import tkinter as tk

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .feedback_windows import recognize
from .learning import Learner


def check(destination):
    report = {"game_inputs": 0}
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
        image = Image.new("RGB", (700, 100), "white")
        ImageDraw.Draw(image).text((15, 15), "Fishing catch confirmed", font=ImageFont.truetype("arial.ttf", 32), fill="black")
        texts = recognize(cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR))
        if "fishing" not in " ".join(texts).lower():
            raise RuntimeError("Native Windows-OCR erkannte das Kontrollbild nicht: " + repr(texts))
        with tempfile.TemporaryDirectory() as folder:
            learner = Learner(folder)
            learner.begin(np.full((100, 100, 3), 100, np.uint8), .72)
            learner.finish("confirmed")
            if not Learner(folder).state["scenes"]:
                raise RuntimeError("Lernspeicher nicht lesbar")
        report.update(package="PASS", gui="PASS", native_ocr="PASS", learning_persistence="PASS")
    except Exception as error:
        report.update(package="FAIL", error=str(error))
    Path(destination).write_text(json.dumps(report, indent=2))
    return 0 if report["package"] == "PASS" else 1
