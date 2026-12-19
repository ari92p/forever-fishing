import os, tempfile, time, unittest
import numpy as np
from helpers import fish, reset_fish
import matcher


def blocks(x):
    return [x[i:i + fish.BLOCK] for i in range(0, len(x) - fish.BLOCK + 1, fish.BLOCK)]


class DetectorTests(unittest.TestCase):
    def setUp(self):
        reset_fish()

    def test_silence_never_triggers(self):
        det = fish.BiteDetector()
        self.assertFalse(any(det.feed(b) for b in blocks(np.zeros(fish.SR * 3, np.float32))))

    def test_quiet_background_does_not_trigger(self):
        det = fish.BiteDetector(); rng = np.random.default_rng(1)
        x = (rng.standard_normal(fish.SR * 3) * 0.004).astype(np.float32)        # level far below BITE_RMS
        self.assertFalse(any(det.feed(b) for b in blocks(x)))

    def test_loud_sound_triggers_after_the_window_fills(self):
        det = fish.BiteDetector(); rng = np.random.default_rng(2)
        x = (rng.standard_normal(fish.SR) * 0.2).astype(np.float32)
        hits = [det.feed(b) for b in blocks(x)]
        self.assertFalse(any(hits[:det.n - 1])); self.assertTrue(hits[det.n - 1])
        self.assertGreater(det.level, fish.BITE_RMS)

    def test_reset_clears_the_window(self):
        det = fish.BiteDetector()
        for b in blocks(np.ones(fish.SR, np.float32) * 0.3): det.feed(b)
        det.reset(); self.assertEqual(det.sq, [])

    def test_lower_minimum_loudness_catches_quieter_sounds(self):
        fish.MIN_LOUDNESS = 90; fish.apply_min_loudness(); high = fish.CONFIRM_RMS
        fish.MIN_LOUDNESS = 10; fish.apply_min_loudness(); low = fish.CONFIRM_RMS
        self.assertLess(low, high)


class MatcherTests(unittest.TestCase):
    def test_feature_shape_and_scale_independence(self):
        rng = np.random.default_rng(3); x = rng.standard_normal(38400).astype(np.float32)
        f1, f2 = matcher.feature(x), matcher.feature(x * 0.1)
        self.assertEqual(f1.shape, (40,)); self.assertAlmostEqual(matcher.cos(f1, f2), 1.0, places=4)

    def test_similar_spectrum_scores_higher_than_a_different_one(self):
        t = np.arange(38400) / 48000
        low = (np.sin(2 * np.pi * 400 * t) + 0.3 * np.sin(2 * np.pi * 800 * t)).astype(np.float32)
        high = np.sin(2 * np.pi * 6000 * t).astype(np.float32)
        ref = matcher.feature(low)[None, :]
        self.assertGreater(matcher.similarity(low * 0.5, ref), 0.99)
        self.assertLess(matcher.similarity(high, ref), matcher.similarity(low, ref))

    def test_loading_a_long_reference_file_is_fast(self):
        """Regression: finding the loudest 0.8 s took 34 s on Windows (np.convolve) and stalled the first bite."""
        import soundfile as sf
        rng = np.random.default_rng(4)
        path = os.path.join(tempfile.mkdtemp(), "ref.ogg")
        sf.write(path, (rng.standard_normal(22050 * 20) * 0.1).astype(np.float32), 22050, format="OGG")
        t = time.time(); f = matcher._load_ogg(path)
        self.assertLess(time.time() - t, 3.0); self.assertEqual(f.shape, (40,))

    def test_loudest_window_is_found(self):
        import soundfile as sf
        sr = 22050; x = np.zeros(sr * 6, np.float32); t = np.arange(sr) / sr
        x[sr * 1:sr * 2] = (0.1 * np.sin(2 * np.pi * 500 * t)).astype(np.float32)       # a quiet part
        x[sr * 4:sr * 5] = (0.5 * np.sin(2 * np.pi * 3000 * t)).astype(np.float32)      # the loud part
        path = os.path.join(tempfile.mkdtemp(), "ref.ogg"); sf.write(path, x, sr, format="OGG")
        got = matcher._load_ogg(path)
        tt = np.arange(int(0.8 * 48000)) / 48000
        loud = matcher.feature(np.sin(2 * np.pi * 3000 * tt)); quiet = matcher.feature(np.sin(2 * np.pi * 500 * tt))
        self.assertGreater(matcher.cos(got, loud), matcher.cos(got, quiet))

    def test_classify_without_references_accepts(self):
        matcher._refs = ([], [])
        try:
            self.assertEqual(matcher.classify(np.zeros(100, np.float32)), (1.0, True))
        finally:
            matcher._refs = None


if __name__ == "__main__":
    unittest.main()
