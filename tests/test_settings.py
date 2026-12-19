import io, json, os, unittest
from contextlib import redirect_stdout
from helpers import fish, reset_fish


class SettingsTests(unittest.TestCase):
    def setUp(self):
        reset_fish()

    tearDown = setUp

    def write(self, data):
        with open(fish.SETTINGS_FILE, "w") as f:
            json.dump(data, f)

    def load(self, **kw):
        out = io.StringIO()
        with redirect_stdout(out):
            fish.load_settings(**kw)
        return out.getvalue()

    def test_defaults_cover_every_setting_and_are_json(self):
        self.assertEqual(set(fish.DEFAULTS), set(fish.SETTING_KEYS))
        json.dumps(fish.DEFAULTS)
        self.assertIn("KEYCODE_WIN", fish.DEFAULTS)
        self.assertNotIn("KEY_FOREGROUND", fish.DEFAULTS)

    def test_missing_file_keeps_defaults(self):
        self.load()
        self.assertEqual(fish.MIN_LOUDNESS, fish.DEFAULTS["MIN_LOUDNESS"])

    def test_valid_values_are_applied_with_the_right_types(self):
        self.write({"MAX_TIMEOUTS": 7.0, "BITE_TIMEOUT": 20, "LOG_FILE": True, "REACT_DELAY": [0.2, 0.5],
                    "RANDOM_PAUSE_EVERY": [3, 4], "KEYCODE_WIN": 0x70})
        self.load()
        self.assertEqual(fish.MAX_TIMEOUTS, 7); self.assertIsInstance(fish.MAX_TIMEOUTS, int)
        self.assertEqual(fish.BITE_TIMEOUT, 20.0); self.assertIsInstance(fish.BITE_TIMEOUT, float)
        self.assertIs(fish.LOG_FILE, True)
        self.assertEqual(fish.REACT_DELAY, (0.2, 0.5))
        self.assertEqual(fish.RANDOM_PAUSE_EVERY, (3, 4)); self.assertTrue(all(isinstance(x, int) for x in fish.RANDOM_PAUSE_EVERY))
        self.assertEqual(fish.KEYCODE_WIN, 0x70)

    def test_invalid_values_are_skipped_with_a_warning(self):
        self.write({"MAX_TIMEOUTS": "many", "LOG_FILE": 1, "REACT_DELAY": [0.9, 0.1], "LOOT_WAIT": [1], "BITE_TIMEOUT": True})
        out = self.load()
        self.assertEqual(out.count("WARNING"), 5)
        self.assertEqual(fish.LOOT_WAIT, tuple(fish.DEFAULTS["LOOT_WAIT"]))
        self.assertIs(fish.LOG_FILE, fish.DEFAULTS["LOG_FILE"])
        self.assertEqual(fish.BITE_TIMEOUT, fish.DEFAULTS["BITE_TIMEOUT"])
        self.assertEqual(fish.MAX_TIMEOUTS, fish.DEFAULTS["MAX_TIMEOUTS"])
        self.assertEqual(fish.REACT_DELAY, tuple(fish.DEFAULTS["REACT_DELAY"]))

    def test_unreadable_file_keeps_defaults(self):
        with open(fish.SETTINGS_FILE, "w") as f:
            f.write("{ not json")
        self.assertIn("unreadable", self.load())
        self.assertEqual(fish.MAX_TIMEOUTS, fish.DEFAULTS["MAX_TIMEOUTS"])

    def test_only_restricts_to_the_given_keys(self):
        self.write({"MAX_TIMEOUTS": 9, "MIN_LOUDNESS": 20})
        self.load(only={"MIN_LOUDNESS"})
        self.assertEqual(fish.MIN_LOUDNESS, 20)
        self.assertEqual(fish.MAX_TIMEOUTS, fish.DEFAULTS["MAX_TIMEOUTS"])

    def test_old_sensitivity_slider_is_converted(self):
        self.write({"SENSITIVITY": 70})
        self.load()
        self.assertEqual(fish.MIN_LOUDNESS, 30)

    def test_min_loudness_is_clamped_and_moves_the_thresholds(self):
        self.write({"MIN_LOUDNESS": 500}); self.load()
        self.assertEqual(fish.MIN_LOUDNESS, 100)
        self.assertAlmostEqual(fish.CONFIRM_RMS, fish.CONFIRM_LOUD)
        self.write({"MIN_LOUDNESS": 0}); self.load()
        self.assertAlmostEqual(fish.CONFIRM_RMS, fish.CONFIRM_QUIET)
        self.assertLessEqual(fish.BITE_RMS, 0.02)
        self.assertAlmostEqual(fish.BITE_RMS, 0.8 * fish.CONFIRM_QUIET)

    def test_loudness_scale(self):
        self.write({"MIN_LOUDNESS": 50}); self.load()
        self.assertEqual(fish.shown(fish.CONFIRM_RMS), 50)            # a sound at the confirm level shows as the minimum
        self.assertEqual(fish.shown(0.0), 0)
        self.assertEqual(fish.shown(10.0), 100)
        self.assertLess(fish.shown(0.03), fish.shown(0.05))

    def test_timeout_report_text(self):
        self.assertTrue(fish.timeout_report(0.0).startswith("Loudness: "))
        self.assertIn("(too quiet)", fish.timeout_report(0.01, "quiet"))


if __name__ == "__main__":
    unittest.main()
