"""End-to-end test of the fishing loop with a fake WoW: a fake backend (process, visibility, key press) and a fake audio
helper that plays silence, then a loud bite sound, then silence, in real time. No game, no real keys."""
import io, os, sys, threading, time, types, unittest
from contextlib import redirect_stdout
from helpers import fish, reset_fish

TAP = r'''
import os, sys, time, numpy as np
rng = np.random.default_rng(5)
bite_at, bite_len, amp = float(sys.argv[1]), 1.6, float(sys.argv[2])
t0 = time.time(); n = 0
while True:
    t = n * 0.02
    if bite_at <= t < bite_at + bite_len:
        blk = (rng.standard_normal(960) * amp).astype(np.float32)
    else:
        blk = np.zeros(960, np.float32)
    try:
        os.write(1, blk.tobytes())
    except OSError:
        break
    n += 1
    time.sleep(max(0, t0 + n * 0.02 - time.time()))
'''


class FakePlatform(types.ModuleType):
    def __init__(self, bite_at, visible=True, alive=True, amp=0.2):
        super().__init__("fake_platform")
        self.amp, self.bite_at, self.is_visible, self.is_alive, self.presses = amp, bite_at, visible, alive, []
    def wow_pid(self): return 4242
    def alive(self, pid): return self.is_alive
    def wow_visible(self, pid): return self.is_visible
    def press(self, keycode, n, gap_ms, pid): self.presses.append((time.time(), keycode, n))
    def audiotap_cmd(self, pid): return [sys.executable, "-c", TAP, str(self.bite_at), str(self.amp)]


class LoopTests(unittest.TestCase):
    def setUp(self):
        reset_fish()
        fish.SPECTRAL_CHECK = False                      # synthetic noise is not a game sound
        fish.REACT_DELAY, fish.LOOT_WAIT, fish.RECAST_PAUSE = (0.05, 0.1), (0.1, 0.2), (0.05, 0.1)
        fish.RANDOM_PAUSE_EVERY = (50, 60)
        fish.STOP.clear()
        self.real_plat, self.argv = fish.plat, sys.argv
        sys.argv = ["fish.py"]

    def tearDown(self):
        fish.plat, sys.argv = self.real_plat, self.argv
        fish.STOP.clear()
        reset_fish()

    def run_loop(self, plat, stop_after, **settings):
        for k, v in settings.items():
            setattr(fish, k, v)
        fish.plat = plat
        out = io.StringIO()
        timer = threading.Timer(stop_after, fish.STOP.set); timer.start()
        err = None
        with redirect_stdout(out):
            try:
                fish.main()
            except SystemExit as e:
                err = str(e)
            finally:
                timer.cancel()
        return out.getvalue(), err

    def test_cast_bite_reel_cast(self):
        plat = FakePlatform(bite_at=2.5)
        out, err = self.run_loop(plat, 8)
        self.assertIsNone(err, out)
        self.assertIn("Audio ok", out); self.assertIn("BITE after", out); self.assertIn("reeled in (#1)", out)
        self.assertIn("Stopped. 1 bites handled.", out)
        self.assertGreaterEqual(len(plat.presses), 3)                        # cast, reel in, cast again
        self.assertTrue(all(code == fish.KEYCODE_WIN if sys.platform == "win32" else code == fish.KEYCODE
                            for _, code, _ in plat.presses))
        self.assertGreater(plat.presses[1][0] - plat.presses[0][0], 2.5)      # the reel-in comes after the bite, not before

    def test_dry_run_sends_no_keys(self):
        plat = FakePlatform(bite_at=2.5); sys.argv = ["fish.py", "--dry"]
        out, err = self.run_loop(plat, 6)
        self.assertIn("DRY RUN", out); self.assertEqual(plat.presses, [])

    def test_quiet_sound_is_ignored_at_the_default_minimum(self):
        plat = FakePlatform(bite_at=2.5, amp=0.03)
        out, err = self.run_loop(plat, 8)
        self.assertIn("Too quiet", out); self.assertNotIn("reeled in", out)
        self.assertEqual(len(plat.presses), 1)                                # only the first cast

    def test_the_same_sound_counts_with_a_lower_minimum(self):
        plat = FakePlatform(bite_at=2.5, amp=0.03)
        import json
        with open(fish.SETTINGS_FILE, "w") as f:
            json.dump({"MIN_LOUDNESS": 10}, f)                                # re-read before every cast, like the window's slider
        out, err = self.run_loop(plat, 8)
        self.assertIn("reeled in (#1)", out)

    def test_timeout_casts_again_and_reports_loudness(self):
        plat = FakePlatform(bite_at=999)
        out, err = self.run_loop(plat, 6, BITE_TIMEOUT=1.5)
        self.assertIn("Timeout (1/", out); self.assertIn("Loudness: 0", out)
        self.assertGreaterEqual(len(plat.presses), 2)

    def test_too_many_timeouts_abort(self):
        plat = FakePlatform(bite_at=999)
        out, err = self.run_loop(plat, 15, BITE_TIMEOUT=1.0, MAX_TIMEOUTS=2)
        self.assertEqual(err, "ERROR: Too many timeouts in a row")

    def test_wow_closing_aborts(self):
        plat = FakePlatform(bite_at=999, alive=False)
        out, err = self.run_loop(plat, 8, ENV_CHECK_EVERY=0.1)
        self.assertEqual(err, "ERROR: WoW closed")

    def test_hidden_wow_aborts_before_a_key_press(self):
        plat = FakePlatform(bite_at=999, visible=False)
        out, err = self.run_loop(plat, 8)
        self.assertEqual(err, "ERROR: WoW not visible"); self.assertEqual(plat.presses, [])

    def test_failed_key_press_aborts_with_the_reason(self):
        plat = FakePlatform(bite_at=999)
        def boom(*a): raise RuntimeError("Key press blocked")
        plat.press = boom
        out, err = self.run_loop(plat, 8)
        self.assertEqual(err, "ERROR: Key press blocked")

    def test_missing_wow_aborts_at_start(self):
        plat = FakePlatform(bite_at=999); plat.wow_pid = lambda: None
        out, err = self.run_loop(plat, 3)
        self.assertEqual(err, "ERROR: WoW is not running")


if __name__ == "__main__":
    unittest.main()
