#!/usr/bin/env python3
"""Fishing loop: listens to WoW's audio and reacts to the bite.

  .venv/bin/python fish.py            # run the loop
  .venv/bin/python fish.py --dry      # detect only, do not send keys
  .venv/bin/python fish.py --replay samples/full.raw   # run the detector against a recording
  .venv/bin/python fish.py --key-test # send the key once (tests the Accessibility permission)
(on Windows: .venv\\Scripts\\python.exe fish.py ...)

Stop with Ctrl-C in a terminal. The loop also stops by itself when something goes wrong
(WoW closed or not visible, no audio, too many timeouts or false bites, missing permission).
"""
import collections, json, math, os, queue, random, subprocess, sys, threading, time, wave
import numpy as np
import matcher, sounds
if sys.platform == "win32":
    import platform_win as plat
else:
    import platform_mac as plat

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- Settings ------------------------------------------------------------
KEYCODE = 42            # macOS: fishing key for cast and reel in (42 = kVK_ANSI_Backslash, '#' on a German keyboard)
KEYCODE_WIN = 0xBF      # Windows: the same key as virtual-key code (0xBF = VK_OEM_2, '#' on a German keyboard)
CAST_PRESSES = 1        # key presses to cast (fixed, not a setting; 2 reels in again immediately)
REEL_PRESSES = 1        # key presses to reel in (fixed, not a setting)
MIN_LOUDNESS = 50       # 0..100, the only audio setting: a sound must be at least this loud to count as a bite
# Internal detection constants (derived from MIN_LOUDNESS or fixed; not user settings):
CONFIRM_LOUD, CONFIRM_QUIET = 0.075, 0.0183   # confirm level at minimum loudness 100 / 0 (50 = 0.037: own bites >= 0.043, other players' <= 0.032)
BITE_RMS = 0.02         # 100 ms RMS above which a sound counts as a bite candidate (derived: min(0.02, 0.8 x confirm level))
CONFIRM_RMS = 0.037     # after the trigger, the 100 ms level must rise this high (derived from MIN_LOUDNESS)
BITE_WINDOW = 0.1       # seconds
REACT_DELAY = (0.35, 0.9)      # reaction time after the bite
LOOT_WAIT = (1.1, 1.6)         # wait after reeling in (the loot sound comes ~0.5 s after and is over after ~1 s)
RECAST_PAUSE = (0.1, 0.5)      # pause before the next cast
CONFIRM_SECONDS = 0.4   # window for the confirm level
SUSTAIN_FROM, SUSTAIN_TO = 0.6, 1.2   # sustain check: time window after the trigger ...
SUSTAIN_RMS = 0.006     # ... in which the mean level must still be this high (UI clicks: <= 0.002, bites: >= 0.019)
SPECTRAL_CHECK = True   # audio comparison: the sound must also spectrally match a bite (matcher.py)
BITE_TIMEOUT = 33.0     # no bite -> cast again
MAX_TIMEOUTS = 4        # this many timeouts in a row -> abort
MAX_IGNORED = 10        # this many ignored sounds (too quiet / too short) without a real bite -> abort
NO_AUDIO_TIMEOUT = 5.0  # no audio data from the WoW tap for this long (WoW minimized / paused) -> abort
ENV_CHECK_EVERY = 3.0   # seconds between WoW checks (running? visible?)
NOT_VISIBLE_LIMIT = 3   # this many "not visible" checks in a row -> abort
RANDOM_PAUSE_EVERY = (5, 12)  # extra pause after a random number of catches
RANDOM_PAUSE_SECONDS = (5, 15) # length of the extra pause
LOG_FILE = False        # write the output of each run to fish.log (overwritten per start)
DEBUG_SAMPLES = False   # debug mode: record the whole run (full.raw) and every bite candidate as WAV into samples_run/<time>/
SR = 48000
BLOCK = SR // 50        # 20 ms
# --------------------------------------------------------------------------

# User settings: the window app writes settings.json, which overrides the defaults above at every start.
SETTING_KEYS = ["KEYCODE", "KEYCODE_WIN",
                "REACT_DELAY", "LOOT_WAIT", "RECAST_PAUSE", "BITE_TIMEOUT", "RANDOM_PAUSE_EVERY", "RANDOM_PAUSE_SECONDS",
                "MIN_LOUDNESS", "LOG_FILE", "DEBUG_SAMPLES",
                "MAX_TIMEOUTS", "MAX_IGNORED", "NO_AUDIO_TIMEOUT", "ENV_CHECK_EVERY", "NOT_VISIBLE_LIMIT"]
DEFAULTS = {k: (list(globals()[k]) if isinstance(globals()[k], tuple) else globals()[k]) for k in SETTING_KEYS}
SETTINGS_FILE = os.environ.get("FISHING_SETTINGS") or f"{HERE}/settings.json"      # the env var is for tests

def apply_min_loudness():
    """Derive the detection thresholds from MIN_LOUDNESS (log scale, 50 = the tuned default)."""
    global MIN_LOUDNESS, CONFIRM_RMS, BITE_RMS
    MIN_LOUDNESS = min(100, max(0, MIN_LOUDNESS))
    CONFIRM_RMS = CONFIRM_LOUD * (CONFIRM_QUIET / CONFIRM_LOUD) ** (1 - MIN_LOUDNESS / 100)
    BITE_RMS = min(0.02, 0.8 * CONFIRM_RMS)

def loudness(rms):
    """Level on the same 0..100 scale as the setting (log scale): a sound is accepted when loudness >= MIN_LOUDNESS.
    Whole numbers are rounded down, so a shown loudness N is always accepted by a minimum of N."""
    return 100 * math.log(max(rms, 1e-6) / CONFIRM_QUIET) / math.log(CONFIRM_LOUD / CONFIRM_QUIET)

def shown(rms):
    return max(0, min(100, math.floor(loudness(rms) + 1e-9)))

def load_settings(only=None):
    """Apply settings.json over the defaults (only: just these keys). Invalid entries are skipped with a warning."""
    try:
        with open(SETTINGS_FILE) as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return
    except Exception as e:
        print(f"WARNING: settings.json unreadable, using defaults: {e}", flush=True)
        return
    if "MIN_LOUDNESS" not in data and isinstance(data.get("SENSITIVITY"), (int, float)):
        data["MIN_LOUDNESS"] = 100 - data["SENSITIVITY"]          # old slider: sensitivity = 100 - minimum loudness
    for k in SETTING_KEYS:
        if k not in data or (only and k not in only):
            continue
        v, d = data[k], DEFAULTS[k]
        ok = (isinstance(v, bool) if isinstance(d, bool)
              else isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v) and v[0] <= v[1] if isinstance(d, list)
              else isinstance(v, (int, float)) and not isinstance(v, bool))
        if not ok:
            print(f"WARNING: settings.json: invalid value for {k}: {v!r} - using the default", flush=True)
            continue
        if isinstance(d, list):
            v = tuple(int(x) for x in v) if all(isinstance(x, int) for x in d) else tuple(float(x) for x in v)
        elif isinstance(d, int) and not isinstance(d, bool):
            v = int(v)
        elif isinstance(d, float):
            v = float(v)
        globals()[k] = v
    apply_min_loudness()

apply_min_loudness()
load_settings()

class BiteDetector:
    """Sliding RMS over 100 ms; returns True when it exceeds BITE_RMS."""
    def __init__(self):
        self.n = int(BITE_WINDOW / 0.02)
        self.sq = []
        self.level = 0.0
    def feed(self, blk):
        self.sq.append(float((blk.astype(np.float64) ** 2).mean()))
        self.sq = self.sq[-self.n:]
        self.level = (sum(self.sq) / self.n) ** 0.5
        return len(self.sq) == self.n and self.level > BITE_RMS
    def reset(self):
        self.sq = []

REASON_TEXT = {"quiet": "too quiet", "short": "too short", "wrong": "wrong sound"}

def timeout_report(peak, reason=None):
    """One line for the window: how loud the loudest sound of this wait was (same scale as MIN_LOUDNESS) and,
    if a bite candidate was ignored, why."""
    return f"Loudness: {shown(peak)}" + (f" ({REASON_TEXT[reason]})" if reason else "")

def wow_pid():
    pid = plat.wow_pid()
    if not pid:
        sys.exit("ERROR: WoW is not running")
    return pid

def press(n):
    code = KEYCODE_WIN if sys.platform == "win32" else KEYCODE
    try:
        plat.press(code, n, 180, wow_pid())
    except RuntimeError as e:
        sys.exit(f"ERROR: {e}")

def rnd(r):
    return random.uniform(*r)

def replay(path):
    a = np.fromfile(path, dtype=np.float32)
    det = BiteDetector(); last = -99; hits = 0
    for i in range(0, len(a) - BLOCK, BLOCK):
        t = i / SR
        if det.feed(a[i:i + BLOCK]) and t - last > 8:
            hits += 1; last = t
            clip = a[max(0, i - int(0.2 * SR)):i + int(0.6 * SR)]
            score, ok = matcher.classify(clip)
            print(f"Bite detected at t={t:6.1f}s  spectral match {score:.2f} {'ok' if ok else 'REJECTED'}")
    print(f"{hits} bites detected")

class AudioReader(threading.Thread):
    """Reads the audio helper's stdout in the background (select() does not work on pipes on Windows)."""
    def __init__(self, proc):
        super().__init__(daemon=True)
        self.proc, self.q, self.err = proc, queue.Queue(), ""
        self.start()
        if proc.stderr is not None:
            threading.Thread(target=self._drain_stderr, daemon=True).start()
    def run(self):
        fd = self.proc.stdout.fileno()
        while True:
            try:
                c = os.read(fd, 65536)
            except OSError:
                c = b""
            self.q.put(c or None)
            if not c:
                return
    def _drain_stderr(self):
        for line in self.proc.stderr:
            line = line.decode("utf-8", "replace").strip()
            if line:
                self.err = line
                print(f"audiotap: {line}", flush=True)
    def get(self, timeout):
        """Next chunk of audio; raises queue.Empty on timeout; exits when the helper ended."""
        c = self.q.get(timeout=timeout)
        if c is None:
            sys.exit("ERROR: Audio tap ended" + (f" ({self.err})" if self.err else ""))
        return c

def read_block(reader, buf):
    while len(buf) < BLOCK * 4:
        try:
            buf += reader.get(NO_AUDIO_TIMEOUT)
        except queue.Empty:
            sys.exit("ERROR: No more audio from WoW")
    return np.frombuffer(buf[:BLOCK * 4], dtype=np.float32), buf[BLOCK * 4:]

STOP = threading.Event()

def watch_stdin():
    """With --watch-stdin (used by the Windows window, which cannot send Ctrl-C): a line "stop" or the end of stdin
    (the window closed or crashed) stops the loop."""
    def run():
        buf = b""
        try:
            fd = sys.stdin.fileno()
            while b"stop" not in buf:
                c = os.read(fd, 256)
                if not c:
                    break                     # stdin closed
                buf += c
        except Exception:
            pass
        print("Stop requested", flush=True)
        STOP.set()
    threading.Thread(target=run, daemon=True).start()

class _Tee:
    """Mirror everything printed to fish.log (overwritten per start) so a run can be reviewed afterwards."""
    def __init__(self, stream, path):
        self.s, self.f = stream, open(path, "w", buffering=1)
    def write(self, t):
        self.s.write(t); self.f.write(t)
    def flush(self):
        self.s.flush(); self.f.flush()

def main():
    if LOG_FILE and "--replay" not in sys.argv:
        sys.stdout = _Tee(sys.stdout, f"{HERE}/fish.log")
    dry = "--dry" in sys.argv
    if "--replay" in sys.argv:
        return replay(sys.argv[sys.argv.index("--replay") + 1])
    if "--key-test" in sys.argv:
        print("Sending the fishing key straight to WoW (whichever window is in front) ..."); press(1); return
    if "--watch-stdin" in sys.argv:
        watch_stdin()
    if SPECTRAL_CHECK:
        matcher.references()          # load the reference sounds now, not during the first bite
    wpid = wow_pid()
    p = subprocess.Popen(plat.audiotap_cmd(wpid), stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    reader = AudioReader(p)
    parent = os.getppid()          # if the parent (window app / terminal) goes away, stop as well
    try:
        buf = reader.get(5)
    except queue.Empty:
        p.terminate()
        sys.exit("ERROR: No audio from the WoW tap")
    print("Audio ok", flush=True)
    det = BiteDetector()
    ring = collections.deque(maxlen=400)   # last 8 s of audio
    total = 0

    env = {"last": 0.0, "hidden": 0}

    def check_env(force=False):
        """WoW still running and visible? Otherwise abort. force=True: check right now (before every key press)."""
        now = time.time()
        if not force and now - env["last"] < ENV_CHECK_EVERY:
            return
        env["last"] = now
        if not plat.alive(wpid):
            sys.exit("ERROR: WoW closed")
        def visible():
            return plat.wow_visible(wpid)
        if visible():
            env["hidden"] = 0
            return
        if force:                       # quick second check against glitches
            time.sleep(0.5)
            if visible():
                env["hidden"] = 0
                return
            sys.exit("ERROR: WoW not visible")
        env["hidden"] += 1
        if env["hidden"] >= NOT_VISIBLE_LIMIT:
            sys.exit("ERROR: WoW not visible")

    def act(n):
        check_env(force=True)
        press(n)

    sample_dir, raw = None, None
    if DEBUG_SAMPLES:
        sample_dir = f"{HERE}/samples_run/{time.strftime('%Y%m%d_%H%M%S')}"
        os.makedirs(sample_dir, exist_ok=True)
        raw = open(f"{sample_dir}/full.raw", "wb")
        print(f"Debug mode: recording to {sample_dir}", flush=True)

    def nxt():
        nonlocal buf, total
        if STOP.is_set():
            raise KeyboardInterrupt
        check_env()
        blk, buf = read_block(reader, buf)
        ring.append(blk); total += 1
        if raw: raw.write(blk.tobytes())
        return blk

    def drain_for(seconds):
        """Keep reading audio while waiting so the pipe does not back up."""
        end = time.time() + seconds
        while time.time() < end:
            nxt()
        det.reset()

    waited = 0.0
    ignored = 0
    wait_peak = 0.0          # loudest 100 ms level since the last cast (for the timeout report)
    reject = (0.0, None)     # (peak, reason) of the loudest ignored bite candidate since the last cast
    shown_sens = None
    state, t_cast, timeouts, catches = "CAST", 0, 0, 0
    catches_until_pause = random.randint(*RANDOM_PAUSE_EVERY)
    print("Starting. Press Ctrl-C to stop." + ("  [DRY RUN]" if dry else ""))
    try:
        while True:
            if os.getppid() != parent:
                sys.exit("ERROR: Parent process ended")
            if state == "CAST":
                load_settings(only={"MIN_LOUDNESS"})     # the slider takes effect from the next cast, no restart needed
                if MIN_LOUDNESS != shown_sens:
                    shown_sens = MIN_LOUDNESS
                    print(f"Minimum loudness {MIN_LOUDNESS}", flush=True)
                wait_peak = 0.0; reject = (0.0, None)
                print(f"[{time.strftime('%H:%M:%S')}] Casting")
                if not dry: act(CAST_PRESSES)
                drain_for(1.5)       # skip the cast sounds
                det.reset(); t_cast = time.time(); state = "WAIT"
                print("Waiting for bite", flush=True)
            elif state == "WAIT":
                blk = nxt()
                triggered = det.feed(blk)
                wait_peak = max(wait_peak, det.level) if len(det.sq) == det.n else wait_peak
                if triggered:
                    trig = total
                    peak = det.level
                    waited = 0.0
                    if CONFIRM_RMS > 0:
                        waited = max(CONFIRM_SECONDS, SUSTAIN_TO if SUSTAIN_RMS > 0 else 0)
                        tail = []
                        for k in range(int(waited / 0.02)):          # watch the rise and the duration
                            b = nxt(); det.feed(b); peak = max(peak, det.level) if k < int(CONFIRM_SECONDS / 0.02) else peak
                            if SUSTAIN_FROM <= (k + 1) * 0.02 < SUSTAIN_TO:
                                tail.append(float(np.sqrt((b.astype(np.float64) ** 2).mean())))
                        sustain = sum(tail) / len(tail) if tail else 1.0
                        score, is_bite, clip = 1.0, True, None
                        if SPECTRAL_CHECK:
                            blocks = list(ring)
                            i0 = len(blocks) - (total - trig) - 1 - 10          # 0.2 s before the trigger
                            clip = np.concatenate(blocks[max(0, i0):i0 + 40])   # ... to 0.6 s after it
                            score, is_bite = matcher.classify(clip)
                        wait_peak = max(wait_peak, peak)
                        reason = ("quiet" if peak < CONFIRM_RMS else "short" if SUSTAIN_RMS > 0 and sustain < SUSTAIN_RMS
                                  else "wrong" if not is_bite else "bite")
                        if sample_dir and clip is not None:   # debug mode: keep every candidate
                            with wave.open(f"{sample_dir}/{reason}_{time.strftime('%H%M%S')}_lvl{peak:.3f}_sp{score:.2f}.wav", "wb") as w:
                                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
                                w.writeframes((np.clip(clip, -1, 1) * 32767).astype(np.int16).tobytes())
                        if reason != "bite":
                            if peak >= reject[0]: reject = (peak, reason)
                            msg = {"quiet": f"Too quiet (loudness {shown(peak)}, needs {MIN_LOUDNESS}) - another player's bite?",
                                   "short": f"Too short (sustain level {sustain:.4f}) - menu/bag?",
                                   "wrong": "Wrong sound - not a bite?"}[reason]
                            print(f"[{time.strftime('%H:%M:%S')}] {msg} ignored (spectral match {score:.2f})", flush=True)
                            ignored += 1
                            if ignored >= MAX_IGNORED:
                                sys.exit("ERROR: Too many false bites in a row")
                            drain_for(4.0 if reason == "quiet" else 3.0)   # let the sound fade out
                            continue
                        print(f"   spectral match {score:.2f}", flush=True)
                    print(f"[{time.strftime('%H:%M:%S')}] BITE after {time.time()-t_cast:.1f}s (loudness {shown(peak)}, level {peak:.3f})")
                    timeouts = 0; ignored = 0; state = "REEL"
                elif time.time() - t_cast > BITE_TIMEOUT:
                    timeouts += 1
                    print(f"Timeout ({timeouts}/{MAX_TIMEOUTS})")
                    print(timeout_report(wait_peak, reject[1]), flush=True)
                    if timeouts >= MAX_TIMEOUTS:
                        sys.exit("ERROR: Too many timeouts in a row")
                    state = "CAST"
            elif state == "REEL":
                drain_for(max(0.05, rnd(REACT_DELAY) - waited))   # subtract the time already spent on the checks

                if not dry: act(REEL_PRESSES)
                catches += 1
                print(f"   reeled in (#{catches})")
                drain_for(rnd(LOOT_WAIT) + rnd(RECAST_PAUSE))
                catches_until_pause -= 1
                if catches_until_pause <= 0:
                    pause = rnd(RANDOM_PAUSE_SECONDS)
                    print(f"   Random pause: {pause:.1f}s")
                    drain_for(pause)
                    catches_until_pause = random.randint(*RANDOM_PAUSE_EVERY)
                state = "CAST"
    except KeyboardInterrupt:
        print(f"\nStopped. {catches} bites handled.")
    finally:
        p.terminate()
        if raw: raw.close()

if __name__ == "__main__":
    if "--defaults" in sys.argv:      # for the window app's settings dialog
        print(json.dumps(DEFAULTS)); sys.exit(0)
    sounds.ensure_sounds()
    main()
