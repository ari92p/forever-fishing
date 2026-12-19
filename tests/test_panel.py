"""Logic of the Windows window (panel_win.py): output parsing, counters, key capture, settings dialog.
Needs a display and opens real (short-lived) windows, so it only runs with FF_UI_TESTS=1."""
import json, os, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
ENABLED = os.environ.get("FF_UI_TESTS") == "1"


@unittest.skipUnless(ENABLED, "set FF_UI_TESTS=1 (needs a display)")
class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global pw
        import panel_win as pw
        pw.SETTINGS = os.path.join(tempfile.mkdtemp(), "settings.json")     # never the user's file
        cls.panel = pw.Panel()
        cls.pump(cls, 0.3)

    @classmethod
    def tearDownClass(cls):
        cls.panel.root.destroy()

    def pump(self, secs=0.1):
        end = time.time() + secs
        while time.time() < end:
            self.panel.root.update(); time.sleep(0.01)

    def setUp(self):
        self.p = self.panel
        self.p.reset_counters(); self.p.stop_notified = False; self.p.mood = "idle"

    def test_bite_line(self):
        self.p.handle("[10:15:02] BITE after 12.3s (loudness 62, level 0.045)")
        self.assertEqual(self.p.last_bite.cget("text"), "Last bite: 12.3 s \u00b7 loudness 62")
        self.assertEqual(self.p.mood, "bite"); self.assertEqual(self.p.status.cget("text"), "Looting \u2026")

    def test_bite_line_without_loudness(self):
        self.p.handle("[10:15:02] BITE after 9.0s")
        self.assertEqual(self.p.last_bite.cget("text"), "Last bite: 9.0 s")

    def test_catch_counter(self):
        for n in range(1, 4):
            self.p.handle(f"reeled in (#{n})")
        self.assertEqual(self.p.catches, 3); self.assertEqual(self.p.big.cget("text"), "3")

    def test_timeout_and_loudness_report(self):
        self.p.handle("Timeout (1/4)"); self.p.handle("Loudness: 39 (too quiet)")
        self.assertEqual(self.p.timeouts, 1); self.assertEqual(self.p.timeout_val.cget("text"), "1")
        self.assertEqual(self.p.last_bite.cget("text"), "Timeout: Loudness 39 (too quiet)")

    def test_random_pause(self):
        self.p.handle("Random pause: 7.2s")
        self.assertEqual(self.p.mood, "pause"); self.assertEqual(self.p.status.cget("text"), "Random pause \u00b7 8 s")

    def test_error_line_shows_the_reason_once(self):
        self.p.notify = lambda reason: setattr(self.p, "_notified", reason)
        self.p.handle("ERROR: WoW closed")
        self.assertEqual(self.p.mood, "error"); self.assertEqual(self.p.status.cget("text"), "Stopped: WoW closed")
        self.assertEqual(self.p._notified, "WoW closed")

    def test_status_lines(self):
        for line, text in (("Casting", "Casting \u2026"), ("Audio ok", "Audio ok"), ("Waiting for bite", "Waiting for bite \u2026")):
            self.p.handle(line); self.assertEqual(self.p.status.cget("text"), text)

    def test_reset_clears_the_counters(self):
        self.p.catches, self.p.timeouts = 5, 2; self.p.last_bite.config(text="x"); self.p.reset_counters()
        self.assertEqual((self.p.catches, self.p.timeouts, self.p.big.cget("text")), (0, 0, "0"))
        self.assertEqual(self.p.last_bite.cget("text"), "No bite yet")

    def test_long_status_is_truncated_not_stretched(self):
        self.p.set_mood("error", "Stopped: " + "very long reason " * 20)
        self.assertTrue(self.p.cv.itemcget(self.p.status.item, "text").endswith("\u2026"))
        self.assertEqual(self.p.root.winfo_width(), pw.px(280))

    def test_all_items_stay_inside_the_window(self):
        W, H = pw.px(280), pw.px(296)
        for it in self.p.cv.find_all():
            b = self.p.cv.bbox(it)
            if b: self.assertTrue(b[0] >= 0 and b[1] >= 0 and b[2] <= W and b[3] <= H, (it, b))

    def test_key_capture_stores_the_virtual_key_code(self):
        class E: keysym = "F5"; keycode = 0x74
        self.p.start_capture(); self.assertTrue(self.p.capturing)
        self.p.on_key(E)
        self.assertFalse(self.p.capturing); self.assertEqual(pw.read_settings()["KEYCODE_WIN"], 0x74)
        self.assertEqual(self.p.key_label.cget("text"), "F5")

    def test_escape_and_modifiers_keep_the_old_key(self):
        pw.write_settings({"KEYCODE_WIN": 0xBF})
        class Mod: keysym = "Shift_L"; keycode = 16
        class Esc: keysym = "Escape"; keycode = 27
        self.p.start_capture(); self.p.on_key(Mod); self.assertTrue(self.p.capturing)
        self.p.on_key(Esc); self.assertFalse(self.p.capturing)
        self.assertEqual(pw.read_settings()["KEYCODE_WIN"], 0xBF)

    def open_settings(self):
        import fish
        s = pw.SettingsWindow(self.p, dict(fish.DEFAULTS)); self.pump(0.2)
        self.addCleanup(lambda: s.win.winfo_exists() and s.win.destroy())
        return s

    def test_settings_save_writes_valid_types(self):
        pw.write_settings({"KEYCODE_WIN": 0x70})
        s = self.open_settings(); s.restore(); s.vars["MAX_TIMEOUTS"][1][0].set("6"); s.vars["REACT_DELAY"][1][0].set("0,4")
        s.save(); d = pw.read_settings()
        self.assertEqual(d["MAX_TIMEOUTS"], 6); self.assertIsInstance(d["MAX_TIMEOUTS"], int)
        self.assertEqual(d["REACT_DELAY"], [0.4, 0.9]); self.assertEqual(d["KEYCODE_WIN"], 0x70)   # the key is kept
        self.assertIsInstance(d["MIN_LOUDNESS"], int); self.assertIsInstance(d["LOG_FILE"], bool)

    def test_settings_validation_messages(self):
        s = self.open_settings(); s.restore()
        cases = (("MAX_TIMEOUTS", 0, "0", "must be at least 1"), ("MAX_TIMEOUTS", 0, "2.5", "whole numbers only"),
                 ("BITE_TIMEOUT", 0, "abc", "numbers only"), ("REACT_DELAY", 0, "2", "must not be larger"))
        for key, idx, text, expect in cases:
            s.restore(); s.vars[key][1][idx].set(text); s.save()
            self.assertIn(expect, s.msg.cget("text"), key)
            self.assertTrue(s.win.winfo_exists())                               # stays open on an error

    def test_settings_restore_defaults(self):
        import fish
        s = self.open_settings(); s.vars["MAX_TIMEOUTS"][1][0].set("9"); s.restore()
        self.assertEqual(s.vars["MAX_TIMEOUTS"][1][0].get(), str(fish.DEFAULTS["MAX_TIMEOUTS"]))
        self.assertIn("Defaults loaded", s.msg.cget("text"))


if __name__ == "__main__":
    unittest.main()
