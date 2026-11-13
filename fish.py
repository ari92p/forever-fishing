#!/usr/bin/env python3
"""Fishing loop: listens to WoW's audio and reacts to the bite.

  .venv/bin/python fish.py            # run the loop
  .venv/bin/python fish.py --dry      # detect only, do not send keys
  .venv/bin/python fish.py --replay samples/full.raw   # run the detector against a recording
  .venv/bin/python fish.py --key-test # send the key once (tests the Accessibility permission)

Stop with Ctrl-C in a terminal. The loop also stops by itself when something goes wrong
(WoW closed or not visible, no audio, too many timeouts or false bites, missing permission).
"""
import collections, os, random, subprocess, sys, time, wave
import numpy as np
import matcher

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- Settings ------------------------------------------------------------
KEYCODE = 42            # '#' on a German keyboard (kVK_ANSI_Backslash)
CAST_PRESSES = 1        # key presses to cast (2 reeled in again immediately)
REEL_PRESSES = 1        # key presses to reel in
BITE_RMS = 0.02         # 100 ms RMS above which a sound counts as a bite candidate (background max ~0.0115)
BITE_WINDOW = 0.1       # seconds
REACT_DELAY = (0.35, 0.9)      # reaction time after the bite
LOOT_WAIT = (1.8, 2.6)         # wait after reeling in (loot)
RECAST_PAUSE = (0.6, 1.4)      # pause before the next cast
CONFIRM_RMS = 0.037     # after the trigger, the 100 ms level must rise this high within CONFIRM_SECONDS
SUSTAIN_FROM, SUSTAIN_TO = 0.6, 1.2   # sustain check: time window after the trigger ...
SUSTAIN_RMS = 0.006     # ... in which the mean level must still be this high (UI clicks: <= 0.002, bites: >= 0.019; 0 = off)
CONFIRM_SECONDS = 0.4   # (own bites: >= 0.043, other players' / distant ones: <= 0.032; 0 = check off)
BITE_TIMEOUT = 28.0     # no bite -> cast again
MAX_TIMEOUTS = 4        # this many timeouts in a row -> abort
MAX_IGNORED = 10        # this many ignored sounds (too quiet / too short) without a real bite -> abort
NO_AUDIO_TIMEOUT = 5.0  # no audio data from the WoW tap for this long (WoW minimized / paused) -> abort
ENV_CHECK_EVERY = 3.0   # seconds between WoW checks (running? visible?)
NOT_VISIBLE_LIMIT = 3   # this many "not visible" checks in a row -> abort
RANDOM_PAUSE_EVERY = (5, 12)  # extra pause after a random number of catches
RANDOM_PAUSE_SECONDS = (5, 15) # length of the extra pause
SR = 48000
BLOCK = SR // 50        # 20 ms
# --------------------------------------------------------------------------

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

def wow_pid():
    out = subprocess.run(["pgrep", "-f", "MacOS/World of Warcraft"], capture_output=True, text=True).stdout.split()
    if not out:
        sys.exit("ERROR: WoW is not running")
    return out[0]

def wow_frontmost():
    front = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True).stdout.strip()
    name = subprocess.run(["lsappinfo", "info", "-only", "name", front], capture_output=True, text=True).stdout
    return "Wow" in name or "World of Warcraft" in name

def press(n):
    r = subprocess.run([f"{HERE}/keypress", str(KEYCODE), str(n), "180", wow_pid()])
    if r.returncode == 3:
        sys.exit("ERROR: Accessibility permission missing")
    if r.returncode != 0:
        sys.exit(f"ERROR: Key press failed ({r.returncode})")

def rnd(r):
    return random.uniform(*r)

def replay(path):
    a = np.fromfile(path, dtype=np.float32)
    det = BiteDetector(); last = -99; hits = 0
    for i in range(0, len(a) - BLOCK, BLOCK):
        t = i / SR
        if det.feed(a[i:i + BLOCK]) and t - last > 8:
            hits += 1; last = t
            print(f"Bite detected at t={t:6.1f}s")
    print(f"{hits} bites detected")

def read_block(p, buf):
    import select
    while len(buf) < BLOCK * 4:
        if not select.select([p.stdout], [], [], NO_AUDIO_TIMEOUT)[0]:
            sys.exit("ERROR: No more audio from WoW")
        c = os.read(p.stdout.fileno(), 65536)
        if not c:
            sys.exit("ERROR: Audio tap ended")
        buf += c
    return np.frombuffer(buf[:BLOCK * 4], dtype=np.float32), buf[BLOCK * 4:]

def main():
    dry = "--dry" in sys.argv
    if "--replay" in sys.argv:
        return replay(sys.argv[sys.argv.index("--replay") + 1])
    if "--key-test" in sys.argv:
        print("Sending '#' straight to WoW (whichever window is in front) ..."); press(1); return
    p = subprocess.Popen([f"{HERE}/audiotap", wow_pid()], stdout=subprocess.PIPE, bufsize=0)
    import select
    parent = os.getppid()          # if the parent (window app / terminal) goes away, stop as well
    if not select.select([p.stdout], [], [], 5)[0]:
        p.terminate()
        sys.exit("ERROR: No audio from the WoW tap")
    print("Audio ok", flush=True)
    buf = b""
    det = BiteDetector()
    ring = collections.deque(maxlen=400)   # last 8 s of audio
    total = 0

    wpid = int(wow_pid())
    env = {"last": 0.0, "hidden": 0}

    def check_env(force=False):
        """WoW still running and visible? Otherwise abort. force=True: check right now (before every key press)."""
        now = time.time()
        if not force and now - env["last"] < ENV_CHECK_EVERY:
            return
        env["last"] = now
        try:
            os.kill(wpid, 0)
        except ProcessLookupError:
            sys.exit("ERROR: WoW closed")
        except PermissionError:
            pass
        def visible():
            return subprocess.run([f"{HERE}/keypress", "--visible", str(wpid)]).returncode != 4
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

    def nxt():
        nonlocal buf, total
        check_env()
        blk, buf = read_block(p, buf)
        ring.append(blk); total += 1
        return blk

    def drain_for(seconds):
        """Keep reading audio while waiting so the pipe does not back up."""
        nonlocal buf
        end = time.time() + seconds
        while time.time() < end:
            nxt()
        det.reset()

    waited = 0.0
    ignored = 0
    state, t_cast, timeouts, catches = "CAST", 0, 0, 0
    catches_until_pause = random.randint(*RANDOM_PAUSE_EVERY)
    print("Starting. Press Ctrl-C to stop." + ("  [DRY RUN]" if dry else ""))
    try:
        while True:
            if os.getppid() != parent:
                sys.exit("ERROR: Parent process ended")
            if state == "CAST":
                print(f"[{time.strftime('%H:%M:%S')}] Casting")
                if not dry: act(CAST_PRESSES)
                drain_for(1.5)       # skip the cast sounds
                det.reset(); t_cast = time.time(); state = "WAIT"
                print("Waiting for bite", flush=True)
            elif state == "WAIT":
                blk = nxt()
                if det.feed(blk):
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
                        if peak < CONFIRM_RMS:
                            print(f"[{time.strftime('%H:%M:%S')}] Too quiet (level {peak:.3f}) - another player's bite? ignored", flush=True)
                            ignored += 1
                            if ignored >= MAX_IGNORED:
                                sys.exit("ERROR: Too many false bites in a row")
                            drain_for(4.0)       # let the sound fade out
                            continue
                        if SUSTAIN_RMS > 0 and sustain < SUSTAIN_RMS:
                            print(f"[{time.strftime('%H:%M:%S')}] Too short (sustain level {sustain:.4f}) - menu/bag? ignored", flush=True)
                            ignored += 1
                            if ignored >= MAX_IGNORED:
                                sys.exit("ERROR: Too many false bites in a row")
                            drain_for(3.0)
                            continue
                    print(f"[{time.strftime('%H:%M:%S')}] BITE after {time.time()-t_cast:.1f}s (level {peak:.3f})")
                    timeouts = 0; ignored = 0; state = "REEL"
                elif time.time() - t_cast > BITE_TIMEOUT:
                    timeouts += 1
                    print(f"Timeout ({timeouts}/{MAX_TIMEOUTS})")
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

main()
