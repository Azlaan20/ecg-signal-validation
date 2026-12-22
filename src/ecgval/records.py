"""Reader for recordings in the format of PhysioNet's MIT-BIH databases (format 212, ``.atr`` annotations).

Reads folders and the ZIP files of PhysioNet without unpacking them. Only what these databases use is supported.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# annotation codes that mark a heart beat (WFDB application guide)
BEATS = {1: "N", 2: "L", 3: "R", 4: "a", 5: "V", 6: "F", 7: "J", 8: "A", 9: "S", 10: "E", 11: "j", 12: "/", 13: "Q",
         25: "B", 30: "?", 34: "e", 35: "n", 38: "f", 41: "r"}  # fmt: skip
FLUTTER_ON, FLUTTER_OFF = 32, 33


@dataclass
class Record:
    name: str
    fs: float
    signals: np.ndarray  # (samples, leads) [mV], NaN where the file marks a missing value
    leads: list[str]
    beats: np.ndarray  # sample index of each annotated beat
    symbols: list[str]
    flutter: list[tuple[int, int]]  # ventricular flutter, no single beats are annotated there


class Archive:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"{self.path} not found; run scripts/download_data.py first")
        self._zip = zipfile.ZipFile(self.path) if self.path.is_file() else None
        names = self._zip.namelist() if self._zip else [p.as_posix() for p in self.path.rglob("*") if p.is_file()]
        self._names = {n.rsplit("/", 1)[-1]: n for n in reversed(names)}

    def _read(self, name: str) -> bytes:
        if name not in self._names:
            raise FileNotFoundError(f"{name} is not in {self.path.name}")
        full = self._names[name]
        return self._zip.read(full) if self._zip else Path(full).read_bytes()

    def record(self, name: str, annotations: bool = True) -> Record:
        fs, n, specs = parse_header(self._read(f"{name}.hea").decode("ascii"))
        raw = decode_212(self._read(specs[0]["file"]), n)
        for k, s in enumerate(specs):
            check = (int(raw[:, k].sum()) - s["checksum"]) % 65536
            if raw[0, k] != s["first"] or check:
                raise ValueError(f"record {name}, lead {s['lead']}: first value or checksum does not fit the header")
        mv = np.where(raw == -2048, np.nan, (raw - [s["zero"] for s in specs]) / [s["gain"] for s in specs])
        samples, codes = parse_annotations(self._read(f"{name}.atr")) if annotations else (np.zeros(0, int), [])
        keep = [i for i, c in enumerate(codes) if c in BEATS]
        on = [int(samples[i]) for i, c in enumerate(codes) if c == FLUTTER_ON]
        off = [int(samples[i]) for i, c in enumerate(codes) if c == FLUTTER_OFF]
        return Record(name, fs, mv, [s["lead"] for s in specs], samples[keep].astype(int),
                      [BEATS[codes[i]] for i in keep], list(zip(on, off)))  # fmt: skip


def parse_header(text: str) -> tuple[float, int, list[dict]]:
    lines = [x.split() for x in text.splitlines() if x.strip() and not x.startswith("#")]
    try:
        n_leads, fs, n = int(lines[0][1]), float(lines[0][2].split("/")[0]), int(lines[0][3])
        specs = []
        for f in lines[1 : 1 + n_leads]:
            if f[1] != "212":
                raise ValueError(f"format {f[1]} is not supported, only 212")
            gain = float(f[2].split("(")[0].split("/")[0]) or 200.0
            specs.append({"file": f[0], "gain": gain, "zero": int(f[4]), "first": int(f[5]), "checksum": int(f[6]),
                          "lead": f[8] if len(f) > 8 else "?"})  # fmt: skip
    except IndexError as e:
        raise ValueError("incomplete header") from e
    if n_leads != 2 or len(specs) != 2:
        raise ValueError(f"expected two leads, got {n_leads}")
    return fs, n, specs


def decode_212(data: bytes, n: int) -> np.ndarray:
    """Two 12-bit values in three bytes."""
    if len(data) < 3 * n:
        raise ValueError(f"signal file is too short: {len(data)} bytes for {n} samples")
    b = np.frombuffer(data[: 3 * n], np.uint8).reshape(-1, 3).astype(np.int32)
    v = np.column_stack([b[:, 0] | (b[:, 1] & 0x0F) << 8, b[:, 2] | (b[:, 1] & 0xF0) << 4])
    return np.where(v > 2047, v - 4096, v)


def parse_annotations(data: bytes) -> tuple[np.ndarray, list[int]]:
    words = np.frombuffer(data[: len(data) // 2 * 2], "<u2")
    t, k = 0, 0
    samples: list[int] = []
    codes: list[int] = []
    while k < len(words):
        code, value = int(words[k]) >> 10, int(words[k]) & 0x3FF
        k += 1
        if code == 0 and value == 0:
            break
        if code == 59:  # SKIP: a 32-bit interval follows, high word first
            if k + 1 >= len(words):
                raise ValueError("annotation file ends inside an interval")
            step = int(words[k]) << 16 | int(words[k + 1])
            t += step - (1 << 32) if step >= 1 << 31 else step
            k += 2
        elif code == 63:  # AUX: text of ``value`` bytes
            k += (value + 1) // 2
        elif code in (60, 61, 62):  # NUM, SUB, CHN
            continue
        else:
            t += value
            samples.append(t)
            codes.append(code)
    return np.array(samples, dtype=int), codes
