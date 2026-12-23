"""Streaming: bounded input buffer, replay of recordings in blocks, handling of missing samples, heart rate."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, field

import numpy as np

from .config import Config
from .detect import BaselineDetector, Beat, QRSDetector, RobustDetector, _FeatureDetector
from .filters import CausalSOS, display_sos
from .quality import Quality, assess


class BoundedBuffer:
    """Queue between acquisition and processing with a fixed capacity in samples.

    If the consumer is too slow, the oldest samples are lost. They are handed on as NaN, so the time axis stays right
    and the loss is visible. ``lost`` counts them.
    """

    def __init__(self, capacity: int):
        if capacity < 1:
            raise ValueError("the capacity must be at least one sample")
        self.capacity = capacity
        self._data: deque[float] = deque()
        self._gap = 0  # lost samples that lie before the oldest stored one
        self.lost = 0

    def __len__(self) -> int:
        return len(self._data)

    def put(self, x: np.ndarray) -> None:
        self._data.extend(np.asarray(x, float).tolist())
        while len(self._data) > self.capacity:
            self._data.popleft()
            self._gap += 1
            self.lost += 1

    def get(self, n: int) -> np.ndarray:
        gap = min(self._gap, n)
        self._gap -= gap
        rest = [self._data.popleft() for _ in range(min(n - gap, len(self._data)))]
        return np.concatenate([np.full(gap, np.nan), rest])


@dataclass
class Update:
    """What one block of input produced."""

    beats: list[Beat] = field(default_factory=list)
    quality: list[Quality] = field(default_factory=list)
    filtered: np.ndarray = field(default_factory=lambda: np.zeros(0))  # causal, NaN where the signal is missing
    heart_rate: float | None = None  # [beats/min], None if unknown


DETECTORS: dict[str, type[_FeatureDetector]] = {
    "improved": QRSDetector,
    "baseline": BaselineDetector,
    "robust": RobustDetector,
}


class StreamProcessor:
    """Causal processing of one lead. The beats do not depend on how the input is cut into blocks."""

    def __init__(self, cfg: Config, detector: str = "improved"):
        self.cfg = cfg
        self.detector: _FeatureDetector = DETECTORS[detector](cfg)
        self.display = CausalSOS(display_sos(cfg))
        self.n = 0  # samples received
        self.interruptions = 0
        self.bridged = 0
        self._waiting = 0  # missing samples whose end has not been seen yet
        self._last_value: float | None = None
        self._broken = True  # the detector has to start afresh with the next valid sample
        self._beats: deque[int] = deque(maxlen=cfg.rr_history + 1)
        self._raw = np.zeros(0)
        self._band = np.zeros(0)
        self._window_start = 0

    def push(self, x: np.ndarray) -> Update:
        x = np.asarray(x, float)
        if x.ndim != 1:
            raise ValueError("one lead at a time")
        x = np.where(np.isinf(x), np.nan, x)
        up = Update()
        ok = np.isfinite(x)
        edges = np.flatnonzero(np.diff(ok)) + 1
        for a, b in zip(np.r_[0, edges], np.r_[edges, len(x)]):
            if b > a:
                self._valid(x[a:b], up) if ok[a] else self._missing(b - a, up)
        self._quality(x, up)
        up.heart_rate = self.heart_rate()
        return up

    def _valid(self, x: np.ndarray, up: Update) -> None:
        gap, self._waiting = self._waiting, 0
        if gap and not self._broken:  # short gap: a straight line, now that its end is known
            assert self._last_value is not None
            line = np.linspace(self._last_value, x[0], gap + 2)[1:-1]
            self.bridged += gap
            up.beats += self._feed(line, up, shown=False)
        if self._broken:
            self.detector.reset(self.n)
            self.display.reset()
            self._broken = False
        up.beats += self._feed(x, up)
        self._last_value = float(x[-1])
        self.n += len(x)

    def _feed(self, x: np.ndarray, up: Update, shown: bool = True) -> list[Beat]:
        y = self.display(x)
        if shown:
            up.filtered = np.concatenate([up.filtered, y])
        beats = self.detector.push(x)
        for b in beats:
            self._beats.append(b.r)
        return beats

    def _missing(self, count: int, up: Update) -> None:
        self._waiting += count
        if self._waiting > self.cfg.samples(self.cfg.max_bridge_s) and not self._broken:
            self._broken = True
            self.interruptions += 1
            self._beats.clear()  # an interval across a gap is not a heart beat interval
        up.filtered = np.concatenate([up.filtered, np.full(count, np.nan)])
        self.n += count

    def heart_rate(self) -> float | None:
        """Median of the last intervals. None after a gap, before two beats, or if the last beat is too old."""
        if len(self._beats) < 3 or self.n - self._beats[-1] > self.cfg.samples(self.cfg.hr_timeout_s):
            return None
        return float(60 * self.cfg.fs / np.median(np.diff(sorted(self._beats))))

    def _quality(self, x: np.ndarray, up: Update) -> None:
        """Fixed windows from the start of the stream. The QRS band is filtered again here, with gaps held constant."""
        self._raw = np.concatenate([self._raw, x])
        size = self.cfg.samples(self.cfg.quality_window_s)
        while len(self._raw) >= size:
            w, self._raw = self._raw[:size], self._raw[size:]
            ok = np.isfinite(w)
            band = np.zeros(0)
            if ok.any():
                held = np.interp(np.arange(size), np.flatnonzero(ok), w[ok])
                taps = self.detector.fir.taps
                band = np.convolve(held - held.mean(), taps, "valid")
            up.quality.append(assess(self.cfg, self._window_start, w, band))
            self._window_start += size


class Replay:
    """A recording as a stream of blocks, always the same for the same input."""

    def __init__(self, x: np.ndarray, block: int):
        if block < 1:
            raise ValueError("the block size must be at least one sample")
        self.x, self.block = np.asarray(x, float), block

    def __iter__(self) -> Iterator[np.ndarray]:
        for a in range(0, len(self.x), self.block):
            yield self.x[a : a + self.block]


@dataclass
class Result:
    beats: list[Beat]
    quality: list[Quality]
    filtered: np.ndarray
    heart_rate: list[tuple[int, float | None]]  # after each block
    interruptions: int
    bridged: int


def process(cfg: Config, x: np.ndarray, block: int = 36, detector: str = "improved") -> Result:
    p = StreamProcessor(cfg, detector)
    beats: list[Beat] = []
    quality: list[Quality] = []
    filtered, rate = [np.zeros(0)], []
    for part in Replay(x, block):
        u = p.push(part)
        beats += u.beats
        quality += u.quality
        filtered.append(u.filtered)
        rate.append((p.n, u.heart_rate))
    return Result(beats, quality, np.concatenate(filtered), rate, p.interruptions, p.bridged)
