"""Offline Windows OCR. No screen access occurs in this module itself."""
import asyncio

import cv2
from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

from . import feedback


def recognize(frame):
    init_apartment(ApartmentType.MULTI_THREADED)
    try:
        engine = OcrEngine.try_create_from_language(Language("de-DE")) or OcrEngine.try_create_from_language(Language("en-US"))
        if engine is None:
            raise RuntimeError("Windows-OCR benötigt das deutsche oder englische Sprachpaket.")
        image = cv2.resize(frame, None, fx=3, fy=3)
        limit = OcrEngine.max_image_dimension
        if max(image.shape[:2]) > limit:
            scale = limit / max(image.shape[:2])
            image = cv2.resize(image, None, fx=scale, fy=scale)
        if image.ndim == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGRA)
        else:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
        writer = DataWriter()
        bitmap = None
        try:
            writer.write_bytes(image.tobytes())
            bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, image.shape[1], image.shape[0])
            async def read():
                return await engine.recognize_async(bitmap)
            result = asyncio.run(read())
            return [line.text for line in result.lines]
        finally:
            if bitmap is not None:
                bitmap.close()
            writer.close()
    finally:
        uninit_apartment()


def loot_lines(frame):
    return feedback.loot_lines(frame, recognize)


def classify(frame, before):
    return feedback.classify(frame, before, recognize)
