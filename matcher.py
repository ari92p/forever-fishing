"""Sound matching: compares the spectral shape (frequency distribution, independent of
loudness) of a loud event with known bite sounds:
  - the game's own bite sounds (assets/sounds/bite/*.ogg)
  - bite recordings from real play (templates.npy)
and with sounds that must NOT trigger (fishing/fishcast.ogg, fishing/fishreelin.ogg)."""
import os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 48000
EDGES = np.geomspace(100, 10000, 41)      # 40 logarithmic bands (the game files are 22 kHz -> up to 10 kHz)
TEMPLATES = f"{HERE}/templates.npy"
SPECTRAL_MIN = 0.85    # minimum similarity to a bite sound

def feature(x):
    """Spectral shape of a clip (dB per band, mean removed)."""
    n = len(x)
    F = np.abs(np.fft.rfft(x.astype(np.float64) * np.hanning(n))) ** 2
    fr = np.fft.rfftfreq(n, 1 / SR)
    b = np.array([F[(fr >= EDGES[i]) & (fr < EDGES[i + 1])].sum() for i in range(40)])
    d = 10 * np.log10(b + 1e-12)
    return d - d.mean()

def cos(u, v):
    return float(u @ v / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-12))

def load():
    return np.load(TEMPLATES) if os.path.exists(TEMPLATES) else np.zeros((0, 40))

def similarity(x, templates=None):
    """Highest similarity (0..1) to any template."""
    t = load() if templates is None else templates
    if len(t) == 0:
        return 1.0
    f = feature(x)
    return max(cos(f, v) for v in t)

_refs = None

def _load_ogg(path, win=0.8):
    import soundfile as sf
    d, sr = sf.read(path, dtype="float32")
    if d.ndim > 1:
        d = d.mean(axis=1)
    x = np.interp(np.linspace(0, len(d) - 1, int(len(d) * SR / sr)), np.arange(len(d)), d).astype(np.float32)
    L = int(win * SR)
    if len(x) <= L:
        return feature(np.pad(x, (0, L - len(x))))
    c = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    i = int((c[L:] - c[:-L]).argmax())                              # loudest 0.8 s (sliding sum)
    return feature(x[i:i + L])

def references():
    """(bite features, reject features); loaded once. Missing files/soundfile -> that part is empty."""
    global _refs
    if _refs is None:
        bite, reject = [], []
        try:
            import glob
            snd = f"{HERE}/assets/sounds"
            for f in sorted(glob.glob(f"{snd}/bite/*.ogg")) :
                if os.path.exists(f): bite.append(_load_ogg(f))
            for n in ("fishcast", "fishreelin"):
                f = f"{snd}/fishing/{n}.ogg"
                if os.path.exists(f): reject.append(_load_ogg(f))
        except Exception as e:
            print(f"WARNING: game sounds not usable for the audio comparison: {e}", flush=True)
        bite += list(load())
        _refs = (bite, reject)
    return _refs

def classify(x):
    """Returns (score, is_bite). score = best similarity (0..1) to a bite sound; is_bite also requires
    the clip to be closer to a bite than to the cast/reel-in sounds. No references -> always True."""
    bite, reject = references()
    if not bite:
        return 1.0, True
    f = feature(x)
    score = max(cos(f, v) for v in bite)
    worst = max((cos(f, v) for v in reject), default=-1.0)
    return score, score >= SPECTRAL_MIN and score >= worst

def add_template(x):
    t = load()
    np.save(TEMPLATES, np.vstack([t, feature(x)]) if len(t) else feature(x)[None, :])

if __name__ == "__main__":
    # Build templates from the first recording: window [trigger - 0.2 s, trigger + 0.6 s]
    a = np.fromfile(f"{HERE}/samples/full.raw", dtype=np.float32)
    triggers = [43.4, 68.3, 95.1, 111.1, 127.9]      # times at which the detector fired
    feats = [feature(a[int((t - 0.2) * SR):int((t + 0.6) * SR)]) for t in triggers]
    np.save(TEMPLATES, np.array(feats))
    print("Templates saved:", len(feats))
    for i, f in enumerate(feats):
        others = [cos(f, g) for j, g in enumerate(feats) if j != i]
        print(f"  Template {i+1}: best similarity to the others = {max(others):.2f}")
