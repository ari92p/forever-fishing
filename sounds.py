"""Game sound files: checked at startup, downloaded from wago.tools (CASC) if missing.
The files are Blizzard's, so they are not part of the repo (assets/sounds/ is in .gitignore)."""
import os, sys, tempfile, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SOUNDS_DIR = os.path.join(HERE, "assets", "sounds")
URL = "https://wago.tools/api/casc/{fid}?download"

# relative path -> CASC file ID
SOUNDS = {
    # fish bites (bobber dips)
    "bite/fishingbobber_ver2_1.ogg": 569285,
    "bite/fishingbobber_ver2_2.ogg": 568970,
    "bite/fishingbobber_ver2_3.ogg": 569044,
    "bite/fishbite.ogg": 569816,
    # fishing sounds that are no bite (cast, reel in)
    "fishing/fishcast.ogg": 569807,
    "fishing/fishreelin.ogg": 569808,
}


def ensure_sounds(log=lambda m: print(m, flush=True)):
    """Download missing sound files. Returns True if all files are present afterwards."""
    ok = True
    for rel, fid in SOUNDS.items():
        path = os.path.join(SOUNDS_DIR, rel)
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        log(f"Downloading {rel} ...")
        try:
            req = urllib.request.Request(URL.format(fid=fid), headers={"User-Agent": "forever-fishing"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            if not data.startswith(b"OggS"):
                raise ValueError("not an Ogg file")
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.chmod(tmp, 0o644)
            os.replace(tmp, path)   # atomic: no half-written files
        except Exception as e:
            log(f"WARNING: could not download {rel}: {e}")
            ok = False
    return ok


if __name__ == "__main__":
    sys.exit(0 if ensure_sounds() else 1)
