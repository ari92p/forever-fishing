"""Sound matching: compares the spectral shape of a loud event with the known
bite templates (templates.npy). Currently not used by fish.py's detection."""
import os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 48000
EDGES = np.geomspace(100, 12000, 41)      # 40 logarithmic bands
TEMPLATES = f"{HERE}/templates.npy"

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
