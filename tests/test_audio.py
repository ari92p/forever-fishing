import os, queue, subprocess, sys, threading, time, unittest
import numpy as np
from helpers import fish, reset_fish


def fake_tap(code):
    return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)


class AudioReaderTests(unittest.TestCase):
    def setUp(self):
        reset_fish()

    def test_blocks_have_the_right_size_and_content(self):
        p = fake_tap("import os,numpy as np\nos.write(1,(np.arange(4000,dtype=np.float32)/4000).tobytes())\nimport time; time.sleep(2)")
        r = fish.AudioReader(p); buf = b""
        blk, buf = fish.read_block(r, buf)
        self.assertEqual(blk.shape, (fish.BLOCK,)); self.assertEqual(blk.dtype, np.float32)
        self.assertAlmostEqual(float(blk[100]), 100 / 4000, places=5)
        p.kill()

    def test_chunks_that_split_a_sample_are_reassembled(self):
        p = fake_tap("import os,time,numpy as np\nb=np.ones(960,np.float32).tobytes()\nos.write(1,b[:1001]); time.sleep(0.2); os.write(1,b[1001:]*1+b)\ntime.sleep(2)")
        r = fish.AudioReader(p); buf = b""
        blk, buf = fish.read_block(r, buf)
        self.assertTrue(np.all(blk == 1.0))
        p.kill()

    def test_silence_longer_than_the_limit_stops_the_run(self):
        fish.NO_AUDIO_TIMEOUT = 0.3
        p = fake_tap("import time; time.sleep(5)")
        r = fish.AudioReader(p)
        with self.assertRaises(SystemExit) as c:
            fish.read_block(r, b"")
        self.assertIn("No more audio", str(c.exception)); p.kill()

    def test_helper_exit_reports_its_last_error_line(self):
        p = fake_tap("import sys; sys.stderr.write('no audio object\\n'); sys.stderr.flush()")
        r = fish.AudioReader(p)
        with self.assertRaises(SystemExit) as c:
            for _ in range(20):
                r.get(2)
        self.assertIn("Audio tap ended", str(c.exception)); self.assertIn("no audio object", str(c.exception))

    def test_first_chunk_times_out_with_queue_empty(self):
        p = fake_tap("import time; time.sleep(5)")
        r = fish.AudioReader(p)
        with self.assertRaises(queue.Empty):
            r.get(0.2)
        p.kill()


class StopWatcherTests(unittest.TestCase):
    def run_watcher(self, feed):
        rfd, wfd = os.pipe()
        class FakeStdin:
            def fileno(self): return rfd
        old = sys.stdin; sys.stdin = FakeStdin(); fish.STOP.clear()
        try:
            fish.watch_stdin()
            feed(wfd)
            return fish.STOP.wait(2)
        finally:
            sys.stdin = old
            try: os.close(wfd)                      # first the write end: the watcher thread then sees EOF and ends
            except OSError: pass
            time.sleep(0.3)                         # (closing the read end under a blocked reader hangs on Windows)
            os.close(rfd)
            fish.STOP.clear()

    def test_stop_line_sets_the_flag(self):
        self.assertTrue(self.run_watcher(lambda w: os.write(w, b"stop\n")))

    def test_other_input_does_not_stop(self):
        self.assertFalse(self.run_watcher(lambda w: os.write(w, b"hello\n")))

    def test_closing_stdin_stops_like_a_dead_parent(self):
        self.assertTrue(self.run_watcher(lambda w: os.close(w)))


if __name__ == "__main__":
    unittest.main()
