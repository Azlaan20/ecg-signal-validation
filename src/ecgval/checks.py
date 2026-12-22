"""Checks of sampling and time stamps, and conversion of a time-stamped signal to an even grid with marked gaps."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class SamplingReport:
    samples: int
    measured_fs: float
    duplicates: int
    backwards: int
    gaps: list[tuple[float, float]]  # (start, end) [s] of every gap longer than 1.5 periods
    missing_samples: int
    ok: bool
    problems: list[str]


def check_sampling(t: np.ndarray, fs: float, tolerance: float = 0.01) -> SamplingReport:
    """Compare time stamps [s] with the declared sampling frequency. ``tolerance`` is relative."""
    t = np.asarray(t, float)
    if len(t) < 2:
        return SamplingReport(len(t), float("nan"), 0, 0, [], 0, False, ["fewer than two samples"])
    if not np.all(np.isfinite(t)):
        return SamplingReport(len(t), float("nan"), 0, 0, [], 0, False, ["time stamps contain NaN or infinity"])
    d = np.diff(t)
    duplicates, backwards = int(np.sum(d == 0)), int(np.sum(d < 0))
    forward = d[d > 0]
    measured = float(1 / np.median(forward)) if len(forward) else float("nan")
    long = np.flatnonzero(d > 1.5 / fs)
    missing = int(np.sum(np.round(d[long] * fs) - 1))
    problems = []
    if not abs(measured / fs - 1) <= tolerance:
        problems.append(f"sampling frequency is {measured:.1f} Hz instead of {fs:g} Hz")
    if duplicates:
        problems.append(f"{duplicates} duplicate time stamps")
    if backwards:
        problems.append(f"{backwards} time stamps run backwards")
    if len(long):
        problems.append(f"{len(long)} gaps, {missing} samples missing")
    gaps = [(float(t[i]), float(t[i + 1])) for i in long]
    return SamplingReport(len(t), measured, duplicates, backwards, gaps, missing, not problems, problems)


def to_grid(t: np.ndarray, x: np.ndarray, fs: float, max_length_s: float = 7200.0) -> np.ndarray:
    """Place time-stamped samples on an even grid. Missing samples become NaN, duplicates keep the first value.

    A wrong sampling frequency is refused, because every filter and every time in the result would be wrong.
    """
    t, x = np.asarray(t, float), np.asarray(x, float)
    if t.shape != x.shape or t.ndim != 1:
        raise ValueError("time stamps and samples must be two vectors of the same length")
    if len(t) == 0:
        return np.zeros(0)
    report = check_sampling(t, fs)
    if len(t) > 1 and not abs(report.measured_fs / fs - 1) <= 0.01:
        raise ValueError(report.problems[0])
    if report.backwards:
        raise ValueError(f"{report.backwards} time stamps run backwards")
    if t[-1] - t[0] > max_length_s:
        raise ValueError(f"time stamps span {t[-1] - t[0]:.0f} s, more than the limit of {max_length_s:.0f} s")
    k = np.round((t - t[0]) * fs).astype(int)
    out = np.full(k[-1] + 1, np.nan)
    first = np.unique(k, return_index=True)[1]
    out[k[first]] = x[first]
    return out
