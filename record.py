#!/usr/bin/env python3
"""Calibration: records WoW's audio and saves every loud moment as a WAV clip.
Fish by hand 5-10 times (or trigger the sounds you want to measure) while this runs.

Usage: .venv/bin/python record.py [RMS_threshold=0.003]
Stop with Ctrl-C. Each run writes to a new folder samples_<timestamp>/ (the full recording is full.raw).
"""
import os, subprocess, sys, time, wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = f"{HERE}/samples_{time.strftime('%Y%m%d_%H%M%S')}"   # new folder per run, never overwrites
SR = 48000
BLOCK = SR // 50            # 20 ms
THRESH = float(sys.argv[1]) if len(sys.argv) > 1 else 0.003
PRE, POST = 0.5, 1.5        # seconds before/after the event
COOLDOWN = 3.0              # seconds of quiet before a new event counts

def wow_pid():
    out = subprocess.run(["pgrep", "-f", "MacOS/World of Warcraft"], capture_output=True, text=True).stdout.split()
    if not out:
        sys.exit("WoW is not running.")
    return out[0]

def save_wav(path, data):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(data, -1, 1) * 32767).astype(np.int16).tobytes())

def main():
    os.makedirs(f"{OUT}", exist_ok=True)
    p = subprocess.Popen([f"{HERE}/audiotap", wow_pid()], stdout=subprocess.PIPE)
    full = open(f"{OUT}/full.raw", "wb")
    history = np.zeros(0, dtype=np.float32)   # the whole recording, in memory
    pending = None                             # sample index where the open event started
    last_event = -1e9
    n_events = 0
    print(f"RMS threshold {THRESH}. Go ahead. Ctrl-C stops.")
    buf = b""
    try:
        while True:
            chunk = p.stdout.read(BLOCK * 4)
            if not chunk:
                break
            buf += chunk
            while len(buf) >= BLOCK * 4:
                blk = np.frombuffer(buf[:BLOCK * 4], dtype=np.float32); buf = buf[BLOCK * 4:]
                full.write(blk.tobytes())
                history = np.concatenate([history, blk])
                t = len(history) / SR
                rms = float(np.sqrt((blk ** 2).mean()))
                bar = "#" * min(60, int(rms / THRESH * 10))
                print(f"\r{t:7.1f}s rms={rms:.4f} {bar:<60}", end="", flush=True)
                if rms > THRESH and t - last_event > COOLDOWN and pending is None:
                    pending = len(history)
                    last_event = t
                if pending is not None and len(history) - pending >= POST * SR:
                    s = max(0, pending - int(PRE * SR) - BLOCK)
                    n_events += 1
                    name = f"{OUT}/event_{n_events:02d}.wav"
                    save_wav(name, history[s:pending + int(POST * SR)])
                    print(f"\n-> Event {n_events} saved: {os.path.basename(name)} (t={pending/SR:.1f}s)")
                    pending = None
    except KeyboardInterrupt:
        pass
    finally:
        p.terminate(); full.close()
        print(f"\nDone, {n_events} events.")

main()
