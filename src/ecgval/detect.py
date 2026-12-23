"""Three causal QRS detectors. All work on the same feature, so a comparison shows the decision logic only.

Feature: linear-phase band pass (8 to 20 Hz) -> difference -> root of the mean square over 0.1 s. A QRS complex is
steep, so it gives one clear hump. A hump counts as a candidate once nothing larger follows within ``lookahead_s``.

- ``BaselineDetector``: a candidate is a beat if it exceeds half of the largest value of the last 3 s, plus a refractory
  period. Nothing else.
- ``QRSDetector``: signal and noise level that adapt with every candidate, a check against T waves and a search back for
  missed beats, after the ideas of Pan and Tompkins (1985). Written for this project, not a port of their program.
- ``RobustDetector``: the same, but in strong noise the stricter of both rules counts and nothing is searched back.

All filter delays are constant and known. ``Beat.r`` is corrected for them. ``Beat.decided`` is the newest sample that
was needed, so ``decided - r`` is the true delay of a live system, without computing time.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.ndimage import maximum_filter1d

from .config import Config
from .filters import CausalFIR, qrs_fir


@dataclass(frozen=True)
class Beat:
    r: int  # sample index of the R peak
    decided: int  # sample index at which the decision was made
    strength: float  # feature value [mV/s]
    how: str = "threshold"  # or "search back"
    noisy: bool = False  # RobustDetector: decided in strong noise, so less certain


@dataclass(frozen=True)
class Candidate:
    k: int
    value: float


class _FeatureDetector:
    """Filters, candidate search and R-peak position. Sub-classes decide which candidates are beats."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.fir = CausalFIR(qrs_fir(cfg))
        self.n_int = 2 * (cfg.samples(cfg.integration_s) // 2) + 1
        self.look = cfg.samples(cfg.lookahead_s)
        self.r_half = cfg.samples(cfg.r_window_s)
        self.keep = cfg.samples(cfg.buffer_s)
        self.reset(0)

    def reset(self, start: int) -> None:
        """Forget everything. The next sample has the index ``start``."""
        self.fir.reset()
        self.start = self.first = start  # first: index of the oldest value in the buffers
        self.y = np.zeros(0)  # band-passed signal
        self.power = np.zeros(0)  # squared slope
        self.feature = np.zeros(0)
        self.confirmed = start  # candidates before this index have been handed over
        self.last: Candidate | None = None

    @property
    def end(self) -> int:
        return self.first + len(self.y)

    def push(self, x: np.ndarray) -> list[Beat]:
        x = np.asarray(x, float)
        if not np.all(np.isfinite(x)):
            raise ValueError("the detector needs finite samples; StreamProcessor handles missing ones")
        if len(x) == 0:
            return []
        y = self.fir(x)
        previous = self.y[-1] if len(self.y) else y[0]
        power = (np.diff(y, prepend=previous) * self.cfg.fs) ** 2
        lead = self.power[-(self.n_int - 1) :]
        window = np.concatenate([np.zeros(self.n_int - 1 - len(lead)), lead, power])
        # summed anew for every block: a running sum would collect rounding errors and depend on the block size
        mean = np.lib.stride_tricks.sliding_window_view(window, self.n_int).mean(axis=1)
        self.y = np.concatenate([self.y, y])
        self.power = np.concatenate([self.power, power])
        self.feature = np.concatenate([self.feature, np.sqrt(mean)])
        beats = self._decide(self._candidates())
        drop = len(self.y) - self.keep
        if drop > 0:  # bounded memory
            self.y, self.power, self.feature = self.y[drop:], self.power[drop:], self.feature[drop:]
            self.first += drop
        return beats

    def _candidates(self) -> list[Candidate]:
        ready = self.end - self.look
        lo = max(self.confirmed, self.first)
        if ready <= lo:
            return []
        a = max(lo - self.look, self.first)
        f = self.feature[a - self.first :]
        is_max = f >= maximum_filter1d(f, 2 * self.look + 1, mode="constant", cval=-1.0)
        is_max[1:] &= f[1:] > f[:-1]  # of equal neighbours only the first counts
        k = np.flatnonzero(is_max[lo - a : ready - a]) + lo
        self.confirmed = ready
        return [
            Candidate(int(i), float(self.feature[i - self.first]))
            for i in k
            if self.feature[i - self.first] > self.cfg.min_strength
        ]

    def _beat(self, c: Candidate, decided: int, how: str = "threshold") -> Beat:
        centre = c.k - (self.n_int - 1) // 2
        a = max(centre - self.r_half, self.first)
        part = np.abs(self.y[a - self.first : centre + self.r_half + 1 - self.first])
        self.last = c
        return Beat(max(a + int(np.argmax(part)) - self.fir.delay, self.start), decided, c.value, how)

    def _decide(self, candidates: list[Candidate]) -> list[Beat]:
        raise NotImplementedError


class BaselineDetector(_FeatureDetector):
    SHARE, MEMORY_S = 0.5, 3.0

    def _decide(self, candidates: list[Candidate]) -> list[Beat]:
        out = []
        memory, dead = self.cfg.samples(self.MEMORY_S), self.cfg.samples(self.cfg.refractory_s)
        for c in candidates:
            recent = self.feature[max(c.k - memory, self.first) - self.first : c.k + self.look + 1 - self.first]
            if c.value > self.SHARE * recent.max() and (self.last is None or c.k - self.last.k > dead):
                out.append(self._beat(c, c.k + self.look))
        return out


class QRSDetector(_FeatureDetector):
    def reset(self, start: int) -> None:
        super().reset(start)
        self.signal = self.noise = 0.0
        self.learning: list[Candidate] | None = []
        self.refused: list[Candidate] = []  # since the last beat, for the search back
        self.rr: list[int] = []
        self.deadline: float | None = None

    @property
    def limit(self) -> float:
        return self.noise + self.cfg.threshold * (self.signal - self.noise)

    def _decide(self, candidates: list[Candidate]) -> list[Beat]:
        out: list[Beat] = []
        if self.learning is not None:
            self.learning += candidates
            ready = self.start + self.cfg.samples(self.cfg.learning_s)
            if self.end - self.look < ready:
                return out
            known = [c for c in self.learning if c.k < ready]
            values = [c.value for c in known] or [0.0]
            self.signal, self.noise = 0.7 * max(values), 0.5 * float(np.median(values))
            candidates, self.learning = self.learning, None
            for c in candidates:
                self._judge(c, max(c.k, ready - 1) + self.look, out)
        else:
            for c in candidates:
                self._judge(c, c.k + self.look, out)
        self._search_back(self.end - 1, out)
        return out

    def _judge(self, c: Candidate, now: int, out: list[Beat]) -> None:
        self._search_back(now - 1, out)
        since = c.k - self.last.k if self.last else 1 << 30
        if since <= self.cfg.samples(self.cfg.refractory_s):
            return
        t_wave = (
            self.last is not None
            and since < self.cfg.samples(self.cfg.t_wave_s)
            and c.value < self.cfg.t_wave_slope * self.last.value
        )
        if c.value > self.limit and not t_wave:
            self._accept(c, now, "threshold", 0.125, out)
        else:
            self.noise += 0.125 * (min(c.value, self.signal) - self.noise)
            self.refused.append(c)

    def _accept(self, c: Candidate, now: int, how: str, weight: float, out: list[Beat]) -> None:
        # one large artefact must not blind the detector, so its weight is limited
        self.signal += weight * (min(c.value, 2 * self.signal) - self.signal)
        if self.last is not None:
            self.rr = [*self.rr, c.k - self.last.k][-self.cfg.rr_history :]
        out.append(self._beat(c, now, how))
        self.refused = [r for r in self.refused if r.k > c.k]
        self.deadline = c.k + self.cfg.search_back_rr * self._mean_rr() + self.look

    def _mean_rr(self) -> float:
        return float(np.mean(self.rr)) if self.rr else self.cfg.fs

    def _search_back(self, now: int, out: list[Beat]) -> None:
        """Look again at the refused candidates as soon as a beat is overdue. ``now``: newest usable sample."""
        while self.deadline is not None and now >= self.deadline and self.last is not None:
            at = int(np.ceil(self.deadline))
            dead = self.last.k + self.cfg.samples(self.cfg.t_wave_s)
            known = [
                c
                for c in self.refused
                if dead < c.k <= at - self.look and c.k > at - self.keep + 2 * self.r_half + self.n_int
            ]
            best = max(known, key=lambda c: c.value, default=None)
            if best is not None and best.value > self.cfg.search_back_share * self.limit:
                self._accept(best, at, "search back", 0.25, out)
            else:  # nothing there: become more sensitive step by step
                self.signal = max(self.noise, 0.0) + 0.7 * max(self.signal - self.noise, 0.0)
                self.deadline += self._mean_rr()


class RobustDetector(QRSDetector):
    """Between two beats a clean signal is at rest, so the median of the feature is small against its maximum.
    In noise it is not. The adaptive limit then sinks into the noise, and the search back turns noise into beats.
    So in noise

    - a beat must also reach half of the recent maximum, like in ``BaselineDetector``. The T-wave check is left out
    - the search back waits until the noise has passed
    """

    def _recent(self, k: int) -> np.ndarray:
        """The feature up to the moment at which a candidate at ``k`` can be judged. Nothing newer."""
        a = max(k - self.cfg.samples(self.cfg.noise_memory_s), self.first)
        return self.feature[a - self.first : max(k + self.look + 1 - self.first, 0)]

    def noisy(self, k: int) -> bool:
        part = self._recent(k)
        return len(part) > 0 and float(np.median(part)) > self.cfg.noise_level * float(part.max())

    def _judge(self, c: Candidate, now: int, out: list[Beat]) -> None:
        if not self.noisy(c.k):
            super()._judge(c, now, out)
            return
        self._search_back(now - 1, out)
        if self.last is not None and c.k - self.last.k <= self.cfg.samples(self.cfg.refractory_s):
            return
        recent = float(self._recent(c.k).max())
        if c.value > max(self.cfg.noise_share * recent, self.limit):
            self._accept(c, now, "threshold", 0.125, out)
            out[-1] = replace(out[-1], noisy=True)
        else:
            self.noise += 0.125 * (min(c.value, self.signal) - self.noise)
            self.refused.append(c)

    def _search_back(self, now: int, out: list[Beat]) -> None:
        while self.deadline is not None and now >= self.deadline:
            at = int(np.ceil(self.deadline))
            if self.noisy(at - self.look):
                self.deadline += 0.5 * self._mean_rr()
            else:
                super()._search_back(at, out)
