# Forever Fishing

A small macOS and Windows helper for World of Warcraft (Forever): it listens to WoW's audio, detects the fishing bite and
presses a key to reel in and cast again. A mini window shows status and counters.

> **Note:** Automating input may violate Blizzard's terms of service and can get your account banned.
> Use it at your own risk.

## Requirements

- macOS 14.2 or newer (Core Audio process tap)
- Xcode Command Line Tools (`xcode-select --install`)
- Python 3 with `numpy`
- In WoW: a key bound to "cast / reel in" (the default key code is `#` on a German keyboard, changeable in the settings) and sound on
  (other sounds may be muted, the fishing sounds must not be)

## Install

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./build_app.sh
```

The script builds the helper tools (`audiotap`, `keypress`) and the app `Forever Fishing.app`.
For a custom icon, put an image at `assets/icon_source.png` and run `./build_app.sh` again.

## Usage

1. Open `Forever Fishing.app`. On first use macOS asks for **Accessibility** (to send the key), for **Notifications**
   (to tell you when the loop stops) and, when the loop starts, for **Audio capture** (to read WoW's sound). Allow all.
   At every start the app checks the game sounds and downloads missing ones; **Start** is enabled when they are there.
2. Start WoW and keep its window visible (do not minimize it or move it to another desktop).
3. Press **Start** in the app. ⌘Q quits the app and the loop. The arrow at the top right resets the counters.

It also runs without the app, in a terminal:

```bash
.venv/bin/python fish.py              # run the loop (Ctrl-C stops it)
.venv/bin/python fish.py --dry        # detect only, do not send keys
.venv/bin/python fish.py --key-test   # send the key once (tests the Accessibility permission)
```

## Windows

Same loop, same settings; only the platform parts differ (`platform_win.py`, `audiotap_win.cs`, `panel_win.py`).

**Requirements:** Windows 11 (or Windows 10 build 20348+, needed for per-process audio capture), Python 3.10+ from
python.org (with tcl/tk, the default), the .NET Framework 4 compiler `csc.exe` that ships with Windows. No SDK needed.

**Install:** double-click `setup_win.bat` once (creates `.venv`, installs the packages, builds `audiotap_win.exe`).
**Start:** `start_win.bat` (no console window). Start WoW first and keep its window visible; **Start** is enabled once
the game sounds are there, as on macOS. Closing the window stops the loop.

- **Audio:** `audiotap_win.exe` captures only WoW's sound (WASAPI process loopback), like `audiotap` on the Mac.
- **Key:** double-click the key in the window to change it (stored as `KEYCODE_WIN`, a Windows virtual-key code; default
  `0xBF` = `#` on a German keyboard). The key is sent as window messages straight to WoW, so
  another window may be in front.
- **Administrator:** if WoW runs as administrator, Windows blocks the key from a normal app; start Forever Fishing as administrator too.
- **Loudness:** the thresholds were tuned on a Mac. If bites are missed or other sounds trigger, adjust "Minimum
  loudness"; after a timeout the window shows how loud the loudest sound was.
- **Stopping:** without notifications on Windows, an unexpected stop beeps, brings the window forward and flashes it.

Without the window: `.venv\Scripts\python.exe fish.py [--dry|--key-test]`.

## How it works

- `audiotap.swift` taps the audio of WoW only (Core Audio process tap) and outputs it as Float32 mono.
- `fish.py` analyzes the loudness: a bite is a loud, sustained sound. Short sounds (menu, bags) and quiet
  bites of other players are ignored.
- `matcher.py` adds an audio comparison: the frequency distribution of the sound must match the game's bite
  sounds (`assets/sounds/`, downloaded by `sounds.py`) and recorded bites (`templates.npy`), and not the
  cast/reel-in sounds. Both checks (loudness and spectrum) must pass. Switch off with `SPECTRAL_CHECK` in `fish.py`.
- `keypress.swift` sends the key straight to the WoW process, even when another window is in front, and
  checks the permission and whether WoW is visible.
- `FishingPanel.swift` is the window; it runs `fish.py` in the background and reads its output.

The loop stops by itself (and the app shows a macOS notification) when WoW closes or is not visible, when audio stops arriving, after too many
timeouts or false bites in a row, or when a permission is missing.

## Settings

The gear button in the window opens the settings: timing, one audio setting, safety limits and a debug mode.
Saved values go to `settings.json` (not in git) and apply from the next start; the defaults are at the top of
[`fish.py`](fish.py) (`fish.py --defaults` prints them).

**Minimum loudness** (0-100, default 50): a sound must be at least this loud to count as a bite. Lower also catches
quieter bites, but may react to other players' bites. It is the only audio setting; all other detection thresholds are
internal. It is re-read before every cast, so a change applies without restarting. The loudness is shown on the same
scale: "Last bite: 12.3 s · loudness 62" above the Start button, and when a cast ends in a timeout the same line shows
"Timeout: Loudness 39", so you know how low to set the minimum.

With "Write log file" every run's output is also saved to `fish.log`. Debug mode records the whole run (`full.raw`) and every bite candidate as a WAV clip into `samples_run/<time>/`
(not part of the repo). To record by hand instead: `.venv/bin/python record.py 0.005`.

## License

All rights reserved. You may run the unmodified software for personal, non-commercial use; copying, modifying, redistributing or reusing the code is not allowed without permission. See [LICENSE](LICENSE). The game sounds are Blizzard's and are not part of this repository; they are downloaded on your machine at first start.
