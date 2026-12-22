"""Causal filters with state for streaming, and a zero-phase variant that is for offline display only."""

from __future__ import annotations

import numpy as np
from scipy import signal

from .config import Config


def display_sos(cfg: Config) -> np.ndarray:
    """High pass against baseline wander, notch against mains, low pass against muscle noise."""
    parts = [
        signal.butter(2, cfg.highpass_hz, "highpass", fs=cfg.fs, output="sos"),
        signal.butter(2, cfg.lowpass_hz, "lowpass", fs=cfg.fs, output="sos"),
    ]
    if cfg.mains_hz is not None:
        parts.append(signal.tf2sos(*signal.iirnotch(cfg.mains_hz, cfg.notch_q, fs=cfg.fs)))
    return np.vstack(parts)


def qrs_fir(cfg: Config) -> np.ndarray:
    """Linear-phase band pass. Odd length, so the delay is a whole number of samples: (length - 1) / 2."""
    n = 2 * (cfg.samples(cfg.fir_s) // 2) + 1
    return signal.firwin(n, cfg.band_hz, pass_zero=False, fs=cfg.fs, window="hamming")


class CausalSOS:
    """Second-order sections that keep their state between blocks. The result does not depend on the block size."""

    def __init__(self, sos: np.ndarray):
        self.sos = sos
        self._zi: np.ndarray | None = None

    def reset(self) -> None:
        self._zi = None

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if len(x) == 0:
            return np.zeros(0)
        if self._zi is None:  # start as if the first value had been there forever: no step at the start
            self._zi = signal.sosfilt_zi(self.sos) * x[0]
        y, self._zi = signal.sosfilt(self.sos, x, zi=self._zi)
        return y


class CausalFIR:
    def __init__(self, taps: np.ndarray):
        self.taps = taps
        self._zi: np.ndarray | None = None

    @property
    def delay(self) -> int:
        return (len(self.taps) - 1) // 2

    def reset(self) -> None:
        self._zi = None

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if len(x) == 0:
            return np.zeros(0)
        if self._zi is None:
            self._zi = signal.lfilter_zi(self.taps, 1.0) * x[0]
        y, self._zi = signal.lfilter(self.taps, 1.0, x, zi=self._zi)
        return y


def zero_phase(cfg: Config, x: np.ndarray) -> np.ndarray:
    """The display filter run forwards and backwards. It uses future samples and doubles the attenuation, so it is not
    available in a stream. Nothing in the evaluation uses it."""
    return signal.sosfiltfilt(display_sos(cfg), x)
