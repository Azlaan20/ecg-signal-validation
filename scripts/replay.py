"""Replay a recording and write everything the processor produced as JSON.

    python scripts/replay.py                                      the 60 s extract in tests/fixtures
    python scripts/replay.py --csv my.csv --fs 250 --out out/my.json    columns: time [s], signal [mV]

Every time of the output is in seconds from the first sample.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from ecgval.checks import check_sampling, to_grid
from ecgval.config import Config
from ecgval.evaluate import match, rates
from ecgval.stream import process

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--fs", type=float, default=360.0)
    ap.add_argument("--block", type=int, default=36, help="samples per block; changes nothing in the result")
    ap.add_argument("--detector", choices=["improved", "baseline"], default="improved")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    cfg = Config.load(ROOT / "configs" / "detector.json", fs=a.fs)
    out: dict = {"fs_hz": a.fs, "detector": a.detector}
    beats = None
    if a.csv:
        t, x = np.loadtxt(a.csv, delimiter=",", unpack=True, comments=("#", "t"))
        report = check_sampling(t, a.fs)
        out["sampling"] = {"ok": report.ok, "problems": report.problems}
        x = to_grid(t, x, a.fs)
    else:
        z = np.load(ROOT / "tests" / "fixtures" / "mitdb_119_60s.npz")
        x, beats = z["mv"], z["beats"]
    res = process(cfg, x, a.block, a.detector)
    r = np.array([b.r for b in res.beats], dtype=int)
    out["beats"] = [{"r_s": b.r / a.fs, "decided_s": b.decided / a.fs, "how": b.how} for b in res.beats]
    out["heart_rate_bpm"] = float(60 * a.fs / np.median(np.diff(r))) if len(r) > 2 else None
    out["quality"] = [{"start_s": q.start / a.fs, "label": q.label, "reasons": list(q.reasons)} for q in res.quality]
    out["interruptions"], out["bridged_samples"] = res.interruptions, res.bridged
    if beats is not None:
        m = match(beats, r, round(0.15 * a.fs))
        out["against_reference"] = {"tp": len(m.pairs), "fn": len(m.missed), "fp": len(m.false),
                                    **rates(len(m.pairs), len(m.missed), len(m.false))}  # fmt: skip
    text = json.dumps(out, indent=1) + "\n"
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, newline="\n")
    else:
        print(text)


if __name__ == "__main__":
    main()
