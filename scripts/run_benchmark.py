"""Score both QRS detectors on recordings with reference annotations.

    python scripts/run_benchmark.py --split development --out out/development.json
    python scripts/run_benchmark.py --split heldout --out results/heldout.json

Records, noise parts, tolerance and limits: configs/benchmark.json. Definitions: docs/PROTOCOL.md.
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from ecgval.config import Config
from ecgval.evaluate import bootstrap, heart_rate_error, match, rates, scored
from ecgval.records import Archive
from ecgval.stream import process

ROOT = Path(__file__).resolve().parents[1]
DETECTORS = ("improved", "baseline")


def qrs_size(x: np.ndarray, beats: np.ndarray, fs: float) -> float:
    """Median peak-to-peak size of the annotated beats [mV]."""
    half = round(0.05 * fs)
    size = [
        np.nanmax(x[b - half : b + half]) - np.nanmin(x[b - half : b + half]) for b in beats if half < b < len(x) - half
    ]
    return float(np.median(size))


def add_noise(x: np.ndarray, noise: np.ndarray, snr_db: float, size: float) -> np.ndarray:
    """SNR as in the noise stress test: signal power = (QRS peak-to-peak)^2 / 8, the power of a sine of that size."""
    n = noise[: len(x)] - np.mean(noise[: len(x)])
    return x + n * np.sqrt(size**2 / 8 / 10 ** (snr_db / 10) / np.mean(n**2))


def disturb(kind: str, x: np.ndarray, rec, conf: dict, split: str, data: Path) -> tuple[np.ndarray, list]:
    """One of the test cases. Returns the signal and the removed parts [(start, end)] in samples."""
    c = conf["cases"].get(kind, {})  # "clean" is the recording as it is
    if "noise" in c:
        full = Archive(data / "nstdb-1.0.0.zip").record(c["noise"], annotations=False).signals[:, 0]
        half = len(full) // 2
        part = full[:half] if split == "development" else full[half:]
        return add_noise(x, part, c["snr_db"], qrs_size(x, rec.beats[rec.beats < len(x)], rec.fs)), []
    if "mains_mv" in c:
        return x + c["mains_mv"] * np.sin(2 * np.pi * c["mains_hz"] * np.arange(len(x)) / rec.fs), []
    if "dropouts_s" in c:
        rng = np.random.default_rng(zlib.crc32(rec.name.encode()))
        out, removed = x.copy(), []
        slot = len(x) // len(c["dropouts_s"])
        for k, s in enumerate(rng.permutation(c["dropouts_s"])):
            a = k * slot + int(rng.integers(slot // 4, slot // 2))
            b = a + round(s * rec.fs)
            out[a:b] = np.nan
            removed.append((a, b))
        return out, removed
    return x, []


def run(job) -> tuple[str, str, dict]:
    name, kind, conf, split, data = job
    rec = Archive(data / "mitdb-1.0.0.zip").record(name)
    cfg = Config.load(ROOT / "configs" / "detector.json", fs=rec.fs)
    lead = conf["lead"]
    n = len(rec.signals) if kind == "clean" else round(conf["cases"][kind]["length_s"] * rec.fs)
    x, removed = disturb(kind, rec.signals[:n, lead], rec, conf, split, data)
    out: dict = {"lead": rec.leads[lead]}
    for d in DETECTORS:
        t0 = time.perf_counter()
        res = process(cfg, x, conf["block"], d)
        seconds = time.perf_counter() - t0
        found = np.array([b.r for b in res.beats], dtype=int)
        delay = np.array([(b.decided - b.r) / rec.fs for b in res.beats])
        # after a long gap the detector learns anew; beats in the gap and in that time are counted separately
        blind = [(a, b + round(conf["relearn_s"] * rec.fs)) for a, b in removed if (b - a) / rec.fs > cfg.max_bridge_s]
        excluded = rec.flutter + blind + [r for r in removed if r not in blind]
        ref_ok = scored(rec.beats, rec.fs, n, conf["skip_s"], excluded)
        ref, sym = rec.beats[ref_ok], np.array(rec.symbols)[ref_ok]
        det = found[scored(found, rec.fs, n, conf["skip_s"], excluded)]
        m = match(ref, det, round(conf["tolerance_s"] * rec.fs))
        err = np.array([(det[j] - ref[i]) / rec.fs * 1000 for i, j in m.pairs])
        hr = heart_rate_error(ref, det, rec.fs, n)
        clean = [q.label for q in res.quality]
        s = {"reference": len(ref), "tp": len(m.pairs), "fn": len(m.missed), "fp": len(m.false)}
        s |= rates(s["tp"], s["fn"], s["fp"])
        s["missed_by_type"] = {str(k): int(v) for k, v in zip(*np.unique(sym[m.missed], return_counts=True))}
        s["timing_error_ms"] = {"mean": float(err.mean()), "mean_abs": float(np.abs(err).mean()),
                                "p95_abs": float(np.percentile(np.abs(err), 95))} if len(err) else {}  # fmt: skip
        s["heart_rate_mae_bpm"] = float(np.nanmean(np.abs(hr))) if np.isfinite(hr).any() else None
        s["heart_rate_windows_without_result"] = int(np.isnan(hr).sum())
        s["delay_ms"] = (
            {f"p{p}": float(np.percentile(delay, p) * 1000) for p in (50, 95, 99, 100)} if len(delay) else {}
        )
        s["search_back_share"] = float(np.mean([b.how != "threshold" for b in res.beats])) if res.beats else 0.0
        s["quality_share"] = {q: clean.count(q) / max(len(clean), 1) for q in ("good", "noisy", "unusable")}
        s["runtime_real_time_factor"] = n / rec.fs / seconds
        if removed:
            long = [(a, b) for a, b in removed if (b - a) / rec.fs > cfg.max_bridge_s]  # without the learning time
            inside = sum(int(((found >= a) & (found < b)).sum()) for a, b in long)
            again = [float((found[found >= b].min() - b) / rec.fs) if (found >= b).any() else None for a, b in removed]
            s |= {"interruptions": res.interruptions, "bridged_samples": res.bridged, "beats_in_gaps": inside,
                  "first_beat_after_gap_s": again}  # fmt: skip
        out[d] = s
    return name, kind, out


def pool(rows: dict[str, dict], d: str) -> dict:
    r = [x[d] for x in rows.values()]
    groups = [(x["tp"], x["fn"], x["fp"]) for x in r]
    tp, fn, fp = np.sum(groups, axis=0)
    out: dict = {"records": len(r), "reference": int(tp + fn), "fn": int(fn), "fp": int(fp), **rates(tp, fn, fp)}
    out["interval95"] = {k: bootstrap(groups, k) for k in ("sensitivity", "ppv", "f1")}
    worst = min(rows, key=lambda k: rows[k][d]["f1"])
    out["worst_record"] = {"name": worst, "f1": rows[worst][d]["f1"]}
    out["timing_mean_abs_ms"] = float(
        np.average([x["timing_error_ms"]["mean_abs"] for x in r], weights=[g[0] for g in groups])
    )
    out["heart_rate_mae_bpm"] = float(
        np.mean([x["heart_rate_mae_bpm"] for x in r if x["heart_rate_mae_bpm"] is not None])
    )
    for k in ("p50", "p95", "p99", "p100"):
        out[f"delay_{k}_ms"] = (
            float(np.median([x["delay_ms"][k] for x in r])) if k != "p100" else max(x["delay_ms"][k] for x in r)
        )
    out["runtime_real_time_factor_min"] = min(x["runtime_real_time_factor"] for x in r)
    out["quality_good_share"] = float(np.mean([x["quality_share"]["good"] for x in r]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--split", choices=["development", "heldout"], required=True)
    ap.add_argument("--cases", nargs="*")
    ap.add_argument("--records", nargs="*")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    conf = json.loads((ROOT / "configs" / "benchmark.json").read_text())
    names = a.records or conf["splits"][a.split]
    cases = a.cases or ["clean", *conf["cases"]]
    jobs = [(n, k, conf, a.split, a.data_dir) for k in cases for n in names]
    res: dict = {"split": a.split, "cases": {}}
    with ProcessPoolExecutor(a.workers) as ex:
        for name, kind, out in ex.map(run, jobs):
            res["cases"].setdefault(kind, {"records": {}})["records"][name] = out
    for c in res["cases"].values():
        c["pooled"] = {d: pool(c["records"], d) for d in DETECTORS}
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(res, indent=1, default=float) + "\n", newline="\n")
    for k, c in res["cases"].items():
        for d, p in c["pooled"].items():
            keys = (
                "sensitivity",
                "ppv",
                "f1",
                "fn",
                "fp",
                "timing_mean_abs_ms",
                "heart_rate_mae_bpm",
                "delay_p50_ms",
                "delay_p99_ms",
                "quality_good_share",
            )
            print(
                f"{k:12s}{d:9s}",
                {x: round(p[x], 4) for x in keys},
                p["worst_record"]["name"],
                round(p["worst_record"]["f1"], 3),
                flush=True,
            )


if __name__ == "__main__":
    main()
