"""Signal quality of a window, from simple measures that can be checked by eye."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import Config

GOOD, NOISY, UNUSABLE = "good", "noisy", "unusable"


@dataclass(frozen=True)
class Quality:
    start: int
    end: int
    label: str
    reasons: tuple[str, ...]
    missing_share: float
    noise_ratio: float  # typical size of the QRS band between beats, divided by its peak
    slope_ratio: float = 0.0  # the same for the slope averaged over 0.1 s, which sees strong noise better


def slope_ratio(cfg: Config, band: np.ndarray) -> float:
    """Median over maximum of the slope. In a clean signal the slope rests between the beats, so this is small."""
    n = 2 * (cfg.samples(cfg.integration_s) // 2) + 1
    if len(band) <= n or not np.all(np.isfinite(band)):
        return 1.0
    mean = np.convolve(np.diff(band) ** 2, np.ones(n) / n, "valid")
    top = float(mean.max())
    return float(np.sqrt(max(np.median(mean), 0.0) / top)) if top > 0 else 1.0


def assess(cfg: Config, start: int, raw: np.ndarray, band: np.ndarray) -> Quality:
    """``raw``: input with NaN for missing samples. ``band``: the QRS band of the same window."""
    ok = np.isfinite(raw)
    missing = 1 - float(ok.mean()) if len(raw) else 1.0
    bad, reasons = False, []
    if missing > 0.1:
        reasons.append("missing samples")
        bad = True
    if ok.any():
        x = raw[ok]
        if np.ptp(x) < cfg.flat_mv:
            reasons.append("flat line")
            bad = True
        if np.mean(np.abs(x) >= cfg.rail_mv) > 0.01:
            reasons.append("clipped")
            bad = True
    a = np.abs(band[np.isfinite(band)])
    peak = float(np.percentile(a, 99)) if len(a) else 0.0
    ratio = min(1.0, float(1.48 * np.median(a) / peak)) if peak > 0 else 1.0
    slope = slope_ratio(cfg, band)
    too_noisy = ratio > cfg.max_noise_ratio or (cfg.max_slope_ratio is not None and slope > cfg.max_slope_ratio)
    if not bad and too_noisy:
        reasons.append("noise")
    label = UNUSABLE if bad else NOISY if reasons else GOOD
    return Quality(start, start + len(raw), label, tuple(reasons), missing, ratio, slope)
