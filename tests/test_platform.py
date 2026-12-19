import os, subprocess, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import platform_mac


@unittest.skipIf(sys.platform == "win32", "the macOS backend is not used on Windows")
class MacBackendTests(unittest.TestCase):
    def test_mac_alive(self):
        self.assertTrue(platform_mac.alive(os.getpid()))
        self.assertFalse(platform_mac.alive(2 ** 22 + 12345))

    def test_mac_commands(self):
        cmd = platform_mac.audiotap_cmd(123)
        self.assertEqual(cmd[1:], ["123"]); self.assertTrue(cmd[0].endswith("audiotap"))


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsBackendTests(unittest.TestCase):
    def setUp(self):
        import platform_win
        self.w = platform_win

    def test_wow_exe_names(self):
        for ok in ("Wow.exe", "wow.exe", "WowClassic.exe", "WowB.exe", "WowT.exe", "Wow-64.exe"):
            self.assertTrue(self.w.WOW_EXE.match(ok), ok)
        for bad in ("WowVoiceProxy.exe", "wowhelper.exe", "notwow.exe", "Wow.exe.bak", "chrome.exe"):
            self.assertFalse(self.w.WOW_EXE.match(bad), bad)

    def test_alive(self):
        self.assertTrue(self.w.alive(os.getpid()))
        self.assertFalse(self.w.alive(999999))

    def test_process_list_contains_us(self):
        self.assertIn(os.getpid(), [pid for pid, _ in self.w._processes()])

    def test_no_wow_means_none(self):
        # skipped silently when a WoW is actually running on this machine
        if any(self.w.WOW_EXE.match(e) for _, e in self.w._processes()):
            self.skipTest("WoW is running")
        self.assertIsNone(self.w.wow_pid())

    def test_press_without_a_window_fails_with_a_message(self):
        with self.assertRaises(RuntimeError):
            self.w.press(0xBF, 1, 100, 999999)

    def test_audiotap_command_passes_our_pid(self):
        cmd = self.w.audiotap_cmd(123)
        self.assertEqual(cmd[1:], ["123", str(os.getpid())]); self.assertTrue(cmd[0].endswith("audiotap_win.exe"))

    def test_key_names(self):
        self.assertEqual(self.w.key_name(0x70), "F1"); self.assertEqual(self.w.key_name(0x20), "Space")
        self.assertEqual(self.w.key_name(0x41), "A"); self.assertEqual(self.w.key_name(0x0D), "Return")


if __name__ == "__main__":
    unittest.main()
