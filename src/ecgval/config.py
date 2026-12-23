"""All parameters in one place. Frequencies in Hz, times in seconds, amplitudes in mV."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path


@dataclass(frozen=True)
class Config:
    fs: float = 360.0
    # display and R-peak branch
    highpass_hz: float = 0.5  # baseline wander
    lowpass_hz: float = 40.0  # muscle noise
    mains_hz: float | None = 60.0  # None switches the notch off
    notch_q: float = 30.0
    # QRS branch: linear-phase FIR band pass, so its delay is the same at every frequency
    band_hz: tuple[float, float] = (8.0, 20.0)
    fir_s: float = 0.2
    integration_s: float = 0.1
    # decision
    min_strength: float = 1.0  # [mV/s] smaller humps are never beats, so a flat line stays empty
    refractory_s: float = 0.2
    lookahead_s: float = 0.14  # a peak counts once nothing larger follows within this time, e.g. a QRS after a P wave
    threshold: float = 0.3  # share of the way from the noise level to the signal level
    t_wave_s: float = 0.36  # below this distance a peak must be steep enough to be a beat
    t_wave_slope: float = 0.5
    search_back_rr: float = 1.66  # search back after this many mean RR intervals without a beat
    search_back_share: float = 0.5
    learning_s: float = 2.0
    r_window_s: float = 0.08  # the R peak is searched this far around the QRS energy peak
    # strong noise, used by RobustDetector: the slope never comes to rest between the beats
    noise_level: float = 0.13  # median over maximum of the feature in the last ``noise_memory_s``, noisy above
    noise_memory_s: float = 3.0
    noise_share: float = (
        0.5  # in noise a beat must reach this share of the recent maximum, and nothing is searched back
    )
    # missing data
    max_bridge_s: float = 0.03  # shorter gaps are filled by a straight line, longer ones interrupt the detector
    rr_history: int = 8
    hr_timeout_s: float = 3.0  # no heart rate if the last beat is older
    # quality
    quality_window_s: float = 2.0
    flat_mv: float = 0.02
    rail_mv: float = 5.0
    max_noise_ratio: float = 0.12
    max_slope_ratio: float | None = None  # median over maximum of the feature in the window. None: not used
    buffer_s: float = 10.0

    def __post_init__(self) -> None:
        if not 100 <= self.fs <= 2000:
            raise ValueError(f"sampling frequency {self.fs} Hz is outside 100 to 2000 Hz")
        nyquist = self.fs / 2
        if not 0 < self.highpass_hz < self.lowpass_hz < nyquist:
            raise ValueError("filter limits must satisfy 0 < high pass < low pass < half the sampling frequency")
        if not 0 < self.band_hz[0] < self.band_hz[1] < nyquist:
            raise ValueError("the QRS band must lie between 0 and half the sampling frequency")
        if self.mains_hz is not None and not 0 < self.mains_hz < nyquist:
            raise ValueError("the mains frequency must lie below half the sampling frequency")
        if self.buffer_s < 4:
            raise ValueError("the buffer must hold at least 4 s, the search back needs them")

    def samples(self, seconds: float) -> int:
        return max(1, round(seconds * self.fs))

    @classmethod
    def load(cls, path: str | Path, **changes) -> Config:
        data = {**json.loads(Path(path).read_text()), **changes}
        if unknown := set(data) - {f.name for f in fields(cls)}:
            raise ValueError(f"unknown parameters: {sorted(unknown)}")
        if "band_hz" in data:
            data["band_hz"] = tuple(data["band_hz"])
        return cls(**data)

    def as_dict(self) -> dict:
        return asdict(self)
