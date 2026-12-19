"""Shared test setup: imports fish.py with the settings file pointed at an empty temp file (never the user's settings.json)."""
import os, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_tmp = tempfile.mkdtemp(prefix="ff-tests-")
os.environ["FISHING_SETTINGS"] = os.path.join(_tmp, "settings.json")
import fish  # noqa: E402  (must come after the environment variable)

# The real values of the module, to put back after a test changed them
SNAPSHOT = {k: getattr(fish, k) for k in fish.SETTING_KEYS}
SNAPSHOT.update(CONFIRM_RMS=fish.CONFIRM_RMS, BITE_RMS=fish.BITE_RMS)


def reset_fish():
    for k, v in SNAPSHOT.items():
        setattr(fish, k, v)
    if os.path.exists(fish.SETTINGS_FILE):
        os.remove(fish.SETTINGS_FILE)
