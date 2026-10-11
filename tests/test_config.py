from pathlib import Path
import tempfile
import unittest

from fishing_bot.config import Config


class ConfigTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            config = Config(cast_key="F6")
            config.save(path)
            loaded = Config.load(path)
            self.assertEqual(loaded.cast_key, "F6")
            self.assertEqual(tuple(loaded.region), config.region)

    def test_bad_key_and_out_of_bounds_region(self):
        for config in (Config(cast_key="ALT+F4"), Config(region=(0.9, 0, 0.2, 0.5)), Config(title="")):
            with self.assertRaises(ValueError):
                config.validate()
