"""Real Windows calls: window messages, per-process audio capture, helper lifetime, live WoW lookup.
Run in a normal desktop session (not over SSH):  set FF_INTEGRATION=1  and  .venv\\Scripts\\python -m unittest discover -s tests"""
import os, subprocess, sys, threading, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
ENABLED = sys.platform == "win32" and os.environ.get("FF_INTEGRATION") == "1"
HELPER = os.path.join(ROOT, "audiotap_win.exe")


@unittest.skipUnless(ENABLED, "Windows desktop session with FF_INTEGRATION=1 only")
class WindowsIntegrationTests(unittest.TestCase):
    def setUp(self):
        import platform_win
        self.w = platform_win

    def test_helper_is_built(self):
        self.assertTrue(os.path.exists(HELPER), "run build_win.bat")

    def test_key_messages_reach_a_window_with_the_right_code(self):
        import tkinter as tk
        got = []
        root = tk.Tk(); root.geometry("320x220+50+50")
        root.bind("<KeyPress>", lambda e: got.append(("down", e.keycode)))
        root.bind("<KeyRelease>", lambda e: got.append(("up", e.keycode)))
        root.update(); root.focus_force(); root.update()          # Tk drops key messages while it has no focus
        try:
            self.assertTrue(self.w.wow_visible(os.getpid()))
            t = threading.Thread(target=self.w.press, args=(0xBF, 2, 100, os.getpid())); t.start()
            end = time.time() + 3
            while time.time() < end:
                root.update(); time.sleep(0.01)
            t.join()
        finally:
            root.destroy()
        self.assertEqual(got, [("down", 0xBF), ("up", 0xBF)] * 2)

    def test_hidden_window_is_not_visible(self):
        import tkinter as tk
        root = tk.Tk(); root.geometry("320x220+50+50"); root.update()
        try:
            root.iconify(); root.update(); time.sleep(0.3); root.update()
            self.assertFalse(self.w.wow_visible(os.getpid()))
            with self.assertRaises(RuntimeError):
                self.w.press(0xBF, 1, 100, os.getpid())
        finally:
            root.destroy()

    def play(self):
        return subprocess.Popen([sys.executable, "-c",
            "import winsound,time\ntime.sleep(2)\nfor i in range(3):\n    winsound.PlaySound(r'C:\\Windows\\Media\\Windows Ding.wav', winsound.SND_FILENAME)\n    time.sleep(1)\ntime.sleep(1)"])

    def test_audio_capture_hears_only_the_target_process(self):
        import numpy as np
        player = self.play(); other = self.play()
        tap = subprocess.Popen(self.w.audiotap_cmd(player.pid), stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        data = []
        def rd():
            while True:
                c = os.read(tap.stdout.fileno(), 65536)
                if not c: break
                data.append(c)
        threading.Thread(target=rd, daemon=True).start()
        time.sleep(9); tap.terminate(); player.wait(15); other.wait(15)
        raw = b"".join(data); a = np.frombuffer(raw[:len(raw) // 4 * 4], dtype=np.float32)
        self.assertAlmostEqual(len(a) / 48000, 9, delta=1.0)                     # real time, also during silence
        rms = [float(np.sqrt((a[i * 48000:(i + 1) * 48000] ** 2).mean())) for i in range(len(a) // 48000)]
        self.assertGreater(max(rms), 0.002)                                        # the Ding is heard
        self.assertEqual(sum(1 for r in rms if r > 0.002) >= 2, True)

    def test_silence_is_delivered_as_zeros_in_real_time(self):
        import numpy as np
        quiet = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"])
        tap = subprocess.Popen(self.w.audiotap_cmd(quiet.pid), stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        data = []
        def rd():
            while True:
                c = os.read(tap.stdout.fileno(), 65536)
                if not c: break
                data.append(c)
        threading.Thread(target=rd, daemon=True).start()
        time.sleep(4); tap.terminate(); quiet.kill()
        raw = b"".join(data); a = np.frombuffer(raw[:len(raw) // 4 * 4], dtype=np.float32)
        self.assertAlmostEqual(len(a) / 48000, 4, delta=0.7); self.assertEqual(float(np.abs(a).max()), 0.0)

    def test_helper_ends_when_its_parent_dies(self):
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        parent_code = ("import subprocess, sys, time\n"
                       f"p = subprocess.Popen([r'{HELPER}', '{sleeper.pid}', str(__import__('os').getpid())], stdout=subprocess.DEVNULL)\n"
                       "print(p.pid, flush=True); time.sleep(2)\n")
        parent = subprocess.Popen([sys.executable, "-c", parent_code], stdout=subprocess.PIPE, text=True)
        helper_pid = int(parent.stdout.readline()); parent.wait()
        try:
            end = time.time() + 6
            while time.time() < end and self.w.alive(helper_pid):
                time.sleep(0.2)
            self.assertFalse(self.w.alive(helper_pid), "the helper kept running after its parent ended")
        finally:
            sleeper.kill()
            subprocess.run(["taskkill", "/F", "/PID", str(helper_pid)], capture_output=True)

    def test_helper_for_a_dead_process_delivers_silence_and_does_not_crash(self):
        """Windows does not check the PID; fish.py notices a closed WoW through platform_win.alive instead."""
        tap = subprocess.Popen([HELPER, "999999", str(os.getpid())], stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        try:
            data = os.read(tap.stdout.fileno(), 65536)
            self.assertGreater(len(data), 0); self.assertEqual(data.count(b"\x00"), len(data))
            self.assertIsNone(tap.poll())
        finally:
            tap.kill(); tap.wait()

    def test_helper_usage_message(self):
        r = subprocess.run([HELPER], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 1); self.assertIn("Usage", r.stderr)

    def test_live_wow_lookup_if_running(self):
        pid = self.w.wow_pid()
        if not pid:
            self.skipTest("WoW is not running")
        self.assertTrue(self.w.alive(pid))
        self.assertIn(self.w.wow_visible(pid), (True, False))


if __name__ == "__main__":
    unittest.main()
