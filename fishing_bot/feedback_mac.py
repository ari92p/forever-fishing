"""Native on-device OCR for visible fishing result messages, never game memory."""
import cv2
from collections import Counter
import numpy as np
import objc
from Foundation import NSData
import Vision


def recognize(frame):
    with objc.autorelease_pool():
        return _recognize(frame)


def _recognize(frame):
    ok, encoded = cv2.imencode(".png", cv2.resize(frame, None, fx=3, fy=3))
    if not ok:
        raise RuntimeError("OCR image encoding failed")
    data = NSData.dataWithBytes_length_(encoded.tobytes(), encoded.size)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setRecognitionLanguages_(["de-DE", "en-US"])
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, None)
    success, error = handler.performRequests_error_([request], None)
    if not success:
        raise RuntimeError("OCR failed: " + str(error))
    return [str(observation.topCandidates_(1)[0].string()) for observation in request.results() or []]


from . import feedback


def loot_lines(frame):
    return feedback.loot_lines(frame, recognize)


def classify(frame, before):
    return feedback.classify(frame, before, recognize)
