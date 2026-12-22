"""Artificial ECG for controlled tests. Its shape is a sum of Gaussian waves. It shows no heart condition."""

from __future__ import annotations

import numpy as np

# centre relative to the R peak [s], width [s], height [mV]
WAVES = ((-0.18, 0.025, 0.12), (-0.028, 0.009, -0.12), (0.0, 0.011, 1.1), (0.03, 0.010, -0.25), (0.26, 0.055, 0.28))


def synthetic_ecg(fs: float, seconds: float, bpm: float = 70.0, jitter: float = 0.03, seed: int = 0):
    """Returns (signal [mV], sample index of each R peak). ``jitter``: relative spread of the beat intervals."""
    rng = np.random.default_rng(seed)
    n = round(fs * seconds)
    t = np.arange(n) / fs
    peaks, now = [], 0.5
    while now < seconds - 0.5:
        peaks.append(now)
        now += 60 / bpm * (1 + jitter * float(np.clip(rng.standard_normal(), -2.5, 2.5)))
    x = np.zeros(n)
    r = np.round(np.array(peaks) * fs).astype(int)
    for p in r / fs:
        for centre, width, height in WAVES:
            x += height * np.exp(-0.5 * ((t - p - centre) / width) ** 2)
    return x, r
