"""Matching of detections with reference annotations and the numbers derived from it."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Match:
    pairs: list[tuple[int, int]]  # (index in reference, index in detections)
    missed: list[int]  # reference beats without a detection
    false: list[int]  # detections without a reference beat


def match(reference: np.ndarray, detected: np.ndarray, tolerance: int) -> Match:
    """One-to-one. All pairs inside the tolerance are taken in the order of their distance, the closest first."""
    ref, det = np.asarray(reference, int), np.asarray(detected, int)
    options = []
    for i, r in enumerate(ref):
        a, b = np.searchsorted(det, [r - tolerance, r + tolerance + 1])
        options += [(abs(int(det[j]) - int(r)), i, int(j)) for j in range(a, b)]
    used_r: set[int] = set()
    used_d: set[int] = set()
    pairs = []
    for _, i, j in sorted(options):
        if i not in used_r and j not in used_d:
            used_r.add(i)
            used_d.add(j)
            pairs.append((i, j))
    pairs.sort()
    return Match(
        pairs, [i for i in range(len(ref)) if i not in used_r], [j for j in range(len(det)) if j not in used_d]
    )


def scored(index: np.ndarray, fs: float, n: int, skip_s: float, excluded: list[tuple[int, int]]) -> np.ndarray:
    """Mask of the positions that count: after the start-up time and outside excluded parts (ventricular flutter)."""
    index = np.asarray(index)
    keep = (index >= skip_s * fs) & (index < n)
    for a, b in excluded:
        keep &= ~((index >= a) & (index <= b))
    return keep


def rates(tp: int, fn: int, fp: int) -> dict[str, float]:
    se = tp / (tp + fn) if tp + fn else float("nan")
    ppv = tp / (tp + fp) if tp + fp else float("nan")
    return {"sensitivity": se, "ppv": ppv, "f1": 2 * tp / (2 * tp + fn + fp) if tp + fn + fp else float("nan")}


def heart_rate_error(ref: np.ndarray, det: np.ndarray, fs: float, n: int, window_s: float = 10.0) -> np.ndarray:
    """Error [beats/min] per window, from the median interval of reference and detections. NaN: no rate detected."""
    out = []
    for a in np.arange(0, n - window_s * fs + 1, window_s * fs):
        r, d = (np.diff(x[(x >= a) & (x < a + window_s * fs)]) for x in (ref, det))
        if len(r) >= 2:
            out.append(60 * fs / np.median(d) - 60 * fs / np.median(r) if len(d) >= 2 else np.nan)
    return np.array(out)


def bootstrap(groups: list[tuple[int, int, int]], key: str, n: int = 4000, seed: int = 0) -> tuple[float, float]:
    """95 % interval of a pooled rate if whole patients (tp, fn, fp) are drawn again."""
    g = np.array(groups)
    pick = np.random.default_rng(seed).integers(0, len(g), (n, len(g)))
    tp, fn, fp = g[pick].sum(axis=1).T
    v = {"sensitivity": tp / (tp + fn), "ppv": tp / (tp + fp), "f1": 2 * tp / (2 * tp + fn + fp)}[key]
    return float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))
