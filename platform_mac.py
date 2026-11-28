"""macOS backend for fish.py: finding WoW, the visibility check, key presses and the audio tap
(all done by the small Swift helpers audiotap and keypress)."""
import os, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "macOS"


def wow_pid():
    """PID of the running WoW, or None."""
    out = subprocess.run(["pgrep", "-f", "MacOS/World of Warcraft"], capture_output=True, text=True).stdout.split()
    return int(out[0]) if out else None


def alive(pid):
    """True if the process still exists."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def wow_visible(pid):
    """True if WoW has a visible (not minimized, not on another desktop) window."""
    return subprocess.run([f"{HERE}/keypress", "--visible", str(pid)]).returncode != 4


def press(keycode, n, gap_ms, pid, foreground=False):
    """Send the key straight to the WoW process. Raises RuntimeError with a message on failure."""
    r = subprocess.run([f"{HERE}/keypress", str(keycode), str(n), str(gap_ms), str(pid)])
    if r.returncode == 3:
        raise RuntimeError("Accessibility permission missing")
    if r.returncode != 0:
        raise RuntimeError(f"Key press failed ({r.returncode})")


def audiotap_cmd(pid):
    """Command of the helper that writes WoW's audio as Float32 mono, 48 kHz, to stdout."""
    return [f"{HERE}/audiotap", str(pid)]
