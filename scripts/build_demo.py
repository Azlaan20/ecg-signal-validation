"""Calculate the data of the demo page (site/data.json) from development records. Nothing on the page is drawn by hand.

python scripts/build_demo.py --data-dir data
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from run_benchmark import add_noise, qrs_size  # noqa: E402

from ecgval.config import Config  # noqa: E402
from ecgval.evaluate import match  # noqa: E402
from ecgval.filters import zero_phase  # noqa: E402
from ecgval.records import Archive  # noqa: E402
from ecgval.stream import process  # noqa: E402

SHOWN_S = 40  # length on the page
LEAD_S = 20  # the detector has been running for this long when the page starts
CASES = [
    # key, title, origin, record, start [s], electrode noise [dB], gaps [(start, length) in s after the page start]
    ("normal", "Normal signal", "Recorded signal, replayed", "101", 100, None, []),
    ("ectopic", "Extra beats", "Recorded signal, replayed", "119", 60, None, []),
    ("noisy", "Noise, 6 dB", "Recorded signal with recorded electrode noise added", "119", 60, 6, []),
    ("very_noisy", "Noise, 0 dB", "Recorded signal with recorded electrode noise added", "119", 60, 0, []),
    ("gaps", "Missing samples", "Recorded signal with samples removed", "101", 100, None,
     [(6, 0.02), (12, 0.3), (20, 5.0)]),
    ("difficult", "Difficult recording", "Recorded signal, replayed", "108", 1720, None, []),
]  # fmt: skip


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    edge = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return [(int(a), int(b)) for a, b in zip(edge[::2], edge[1::2])]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--out", type=Path, default=ROOT / "site" / "data.json")
    a = ap.parse_args()
    split = json.loads((ROOT / "configs" / "benchmark.json").read_text())["splits"]["development"]
    cases = []
    for key, title, origin, name, start, snr, gaps in CASES:
        if name not in split:
            raise SystemExit(f"{name} is not a development record")
        rec = Archive(a.data_dir / "mitdb-1.0.0.zip").record(name)
        fs = rec.fs
        cfg = Config.load(ROOT / "configs" / "detector_v2.json", fs=fs)
        first, page = round((start - LEAD_S) * fs), round(LEAD_S * fs)
        last = first + round((LEAD_S + SHOWN_S) * fs)
        x = rec.signals[first:last, 0].copy()
        ref = rec.beats[(rec.beats >= first) & (rec.beats < last)] - first
        if snr is not None:
            noise = Archive(a.data_dir / "nstdb-1.0.0.zip").record("em", annotations=False).signals[:, 0]
            x = add_noise(x, noise, snr, qrs_size(x, ref, fs))
        for s, length in gaps:
            x[page + round(s * fs) : page + round((s + length) * fs)] = np.nan
        time = lambda n, page=page, fs=fs: round((n - page) / fs, 3)  # noqa: E731
        case: dict = {"key": key, "title": title, "origin": origin, "record": name, "lead": rec.leads[0]}
        case["fs"] = fs / 2
        res = process(cfg, x, detector="robust")
        hold = np.where(np.isnan(x), 0.0, x)
        value = lambda y, page=page: [None if np.isnan(v) else round(float(v), 3) for v in y[page::2]]  # noqa: E731
        case["raw"], case["filtered"] = value(x), value(res.filtered)
        case["zero_phase"] = value(np.where(np.isnan(x), np.nan, zero_phase(cfg, hold)))
        case["gaps"] = [[time(p), time(q)] for p, q in runs(np.isnan(x)) if q > page]
        case["heart_rate"] = [[time(n), None if h is None else round(h, 1)] for n, h in res.heart_rate if n >= page]
        case["quality"] = [[time(q.start), q.label, ", ".join(q.reasons)] for q in res.quality if q.start >= page - fs]
        case["detectors"] = {}
        inside = [any(p <= r < q for p, q in runs(np.isnan(x))) for r in ref]
        visible = ref[(ref >= page) & ~np.array(inside, bool)]
        case["reference"] = [time(r) for r in visible]
        for d in ("robust", "improved", "baseline"):
            beats = [b for b in process(cfg, x, detector=d).beats if b.r >= page]
            found = np.array([b.r for b in beats], int)
            m = match(visible, found, round(0.15 * fs))
            false = set(m.false)
            case["detectors"][d] = {
                "beats": [[time(b.r), time(b.decided), int(k not in false)] for k, b in enumerate(beats)],
                "missed": [time(visible[k]) for k in m.missed],
                "tp": len(m.pairs),
                "fn": len(m.missed),
                "fp": len(m.false),
            }
        cases.append(case)
        print(key, {d: [v[k] for k in ("tp", "fn", "fp")] for d, v in case["detectors"].items()})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"seconds": SHOWN_S, "cases": cases}, separators=(",", ":")) + "\n", newline="\n")
    print(a.out.stat().st_size // 1000, "kB")


if __name__ == "__main__":
    main()
