import unittest
from pathlib import Path

import cv2
import numpy as np

from fishing_bot.vision import BiteMonitor, Detector
from scenes import scene, TEMPLATE


class VisionTests(unittest.TestCase):
    def recorded_cork(self, name):
        return cv2.imread(str(Path(__file__).parent / "fixtures" / (name + ".png")))

    def test_recorded_short_bite_is_detected(self):
        rest = self.recorded_cork("cork-rest")
        monitor = BiteMonitor(rest, (60, 59), cork_only=True)
        for _ in range(20):
            self.assertFalse(monitor.update(rest))
        self.assertTrue(monitor.update(self.recorded_cork("cork-short-bite")))

    def test_recorded_tilted_cork_fragments_remain_trackable(self):
        detector = Detector([], cork_detection=True)
        frame = self.recorded_cork("cork-short-bite")
        self.assertGreater(len(detector.corks(frame)), 1)
        match = detector.track(frame, (60, 59))
        self.assertIsNotNone(match)
        self.assertLess(abs(match.x-59), 2)
        self.assertLess(abs(match.y-72), 2)

    def test_recorded_small_brief_bites(self):
        for name in ("cork-six-pixel-bite", "cork-seven-pixel-bite"):
            with self.subTest(name=name):
                path = Path(__file__).parent / "fixtures" / (name + ".npz")
                with np.load(path) as clip:
                    frames, point = clip["frames"], tuple(clip["point"])
                monitor = BiteMonitor(frames[0], point, cork_only=True)
                detected = [i for i, frame in enumerate(frames[1:], 1) if monitor.update(frame)]
                self.assertEqual(detected, [16])

    def test_recorded_bite_with_missing_cork_color(self):
        path = Path(__file__).parent / "fixtures" / "cork-color-lost-bite.npz"
        with np.load(path) as clip:
            frames, point = clip["frames"], tuple(clip["point"])
        monitor = BiteMonitor(frames[0], point)
        detected = [i for i, frame in enumerate(frames[1:], 1) if monitor.update(frame)]
        self.assertEqual(detected[0], 18)

    def test_sideways_color_reflection_is_not_tracked(self):
        frame = np.full((100, 100, 3), (50, 70, 65), dtype=np.uint8)
        frame[62:77, 26:34] = (40, 95, 155)
        self.assertIsNone(Detector([], cork_detection=True).track(frame, (50, 50)))

    def test_own_bobber_is_new_foreign_is_ignored(self):
        match = Detector(TEMPLATE).find(scene(), scene(own=False))
        self.assertIsNotNone(match)
        self.assertLess(abs(match.x-157), 2)
        self.assertLess(abs(match.y-94), 2)

    def test_only_foreign_is_not_targeted(self):
        self.assertIsNone(Detector(TEMPLATE).find(scene(own=False), scene(own=False)))

    def test_ambiguous_new_bobbers_rejected(self):
        self.assertIsNone(Detector(TEMPLATE).find(scene(second=True), scene(own=False)))

    def test_brightness_normalized_matching(self):
        for light in (-25, 20, 40):
            with self.subTest(light=light):
                self.assertIsNotNone(Detector(TEMPLATE).find(scene(light=light), scene(own=False, light=light)))

    def test_light_changes_do_not_trigger(self):
        monitor = BiteMonitor(scene(), (157, 94))
        for light in list(range(30)) + [70, -25, 0] * 10:
            self.assertFalse(monitor.update(scene(light=light)))

    def test_distant_angler_motion_does_not_trigger(self):
        monitor = BiteMonitor(scene(), (157, 94))
        for i in range(60):
            image = scene()
            image[20:65, 10:55] = 230 if i % 2 else 40
            self.assertFalse(monitor.update(image))

    def test_water_noise_does_not_trigger(self):
        rng = np.random.default_rng(99)
        monitor = BiteMonitor(scene(), (157, 94))
        for _ in range(80):
            image = np.clip(scene().astype(np.int16) + rng.integers(-5, 6, scene().shape), 0, 255).astype(np.uint8)
            self.assertFalse(monitor.update(image))

    def test_splash_requires_multiple_frames(self):
        monitor = BiteMonitor(scene(), (157, 94))
        for _ in range(20):
            self.assertFalse(monitor.update(scene()))
        self.assertFalse(monitor.update(scene(splash=True)))
        self.assertTrue(monitor.update(scene()))

    def test_single_frame_flash_rejected(self):
        monitor = BiteMonitor(scene(), (157, 94))
        for _ in range(20):
            monitor.update(scene())
        # Flash confined to tiny UI-sized patch has no large splash support.
        frame = scene()
        frame[90:95, 155:160] = 255
        self.assertFalse(monitor.update(frame))
        self.assertFalse(monitor.update(scene()))

    def test_invalid_template_rejected(self):
        for template in (None, np.zeros((5, 5, 3), dtype=np.uint8), np.zeros((20, 20, 3), dtype=np.uint8)):
            with self.assertRaises(ValueError):
                Detector(template)

    def test_bobber_dip_without_bright_splash(self):
        def frame(y):
            image = np.full((100, 100, 3), (50, 70, 65), dtype=np.uint8)
            image[y:y+6, 48:52] = (40, 95, 155)
            return image
        monitor = BiteMonitor(frame(40), (50, 50))
        for _ in range(20):
            self.assertFalse(monitor.update(frame(40)))
        self.assertFalse(monitor.update(frame(50)))
        self.assertTrue(monitor.update(frame(50)))

    def test_tracking_uses_current_bobber_location(self):
        match = Detector(TEMPLATE).track(scene(), (150, 88))
        self.assertIsNotNone(match)
        self.assertLess(abs(match.x-157), 2)
        self.assertLess(abs(match.y-94), 2)

    def test_cork_fallback_ignores_existing_foreign_cork(self):
        before = np.full((150, 200, 3), (50, 70, 65), dtype=np.uint8)
        before[35:55, 25:35] = (40, 95, 155)
        after = before.copy()
        after[60:80, 110:120] = (40, 95, 155)
        match = Detector(TEMPLATE, cork_detection=True).find(after, before)
        self.assertIsNotNone(match)
        self.assertLess(abs(match.x-115), 2)
        self.assertLess(abs(match.y-70), 2)

    def test_multiple_new_corks_are_ambiguous(self):
        before = np.full((150, 200, 3), (50, 70, 65), dtype=np.uint8)
        after = before.copy()
        after[35:55, 25:35] = (40, 95, 155)
        after[60:80, 110:120] = (40, 95, 155)
        self.assertIsNone(Detector(TEMPLATE, cork_detection=True).find(after, before))
