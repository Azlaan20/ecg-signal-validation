"""Second protocol: three detectors and the quality rating on patients of another database, clean and with noise.

    python scripts/run_noise_benchmark.py --split development --out out/noise_development.json
    python scripts/run_noise_benchmark.py --split heldout --out results/noise_heldout.json

Records, noise and limits: configs/noise_benchmark.json. Definitions: docs/PROTOCOL_V2.md.
"""

from __future__ import annotations

import argparse
import json
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from run_benchmark import ROOT, add_noise, qrs_size
from scipy.signal import resample_poly

from ecgval.config import Config
from ecgval.evaluate import bootstrap, heart_rate_error, match, rates, scored
from ecgval.records import Archive
from ecgval.stream import process

DETECTORS = ("robust", "improved", "baseline")


def noise_part(data: Path, kind: str, conf: dict, split: str, fs: float) -> np.ndarray:
    """Development and held-out noise come from different leads and different halves of the noise recording."""
    rec = Archive(data / "nstdb-1.0.0.zip").record(kind, annotations=False)
    x = rec.signals[:, conf["noise_lead"][split]]
    half = len(x) // 2
    x = x[:half] if split == "development" else x[half:]
    return x if fs == rec.fs else resample_poly(x, round(fs), round(rec.fs))


def disturb(c: dict, x: np.ndarray, beats: np.ndarray, fs: float, data: Path, conf: dict, split: str, name: str):
    """Returns the signal, the removed parts and the noisy parts, both as [(start, end)] in samples."""
    if "noise" in c:
        size = qrs_size(x, beats[beats < len(x)], fs)
        noisy = add_noise(x, noise_part(data, c["noise"], conf, split, fs), c["snr_db"], size)
        if "every_s" not in c:
            return noisy, [], []
        n, out, parts = round(c["every_s"] * fs), x.copy(), []
        for a in range(n, len(x), 2 * n):  # quiet, noisy, quiet, ...
            out[a : a + n] = noisy[a : a + n]
            parts.append((a, min(a + n, len(x))))
        return out, [], parts
    if "mains_mv" in c:
        return x + c["mains_mv"] * np.sin(2 * np.pi * c["mains_hz"] * np.arange(len(x)) / fs), [], []
    if "dropouts_s" in c:
        rng, out, removed = np.random.default_rng(zlib.crc32(name.encode())), x.copy(), []
        slot = len(x) // len(c["dropouts_s"])
        for k, s in enumerate(rng.permutation(c["dropouts_s"])):
            a = k * slot + int(rng.integers(slot // 4, slot // 2))
            removed.append((a, a + round(s * fs)))
            out[slice(*removed[-1])] = np.nan
        return out, removed, []
    return x, [], []


def inside(index: np.ndarray, parts: list[tuple[int, int]]) -> np.ndarray:
    keep = np.zeros(len(index), bool)
    for a, b in parts:
        keep |= (index >= a) & (index < b)
    return keep


def counts(ref: np.ndarray, det: np.ndarray, tolerance: int, parts: list | None = None) -> dict:
    """Matching uses the whole recording. ``parts`` only selects which beats are counted, so borders cost nothing."""
    m = match(ref, det, tolerance)
    pairs = np.array([ref[i] for i, _ in m.pairs], int)
    missed, false = ref[m.missed], det[m.false]
    if parts is not None:
        pairs, missed, false = (v[inside(v, parts)] for v in (pairs, missed, false))
    return {"tp": len(pairs), "fn": len(missed), "fp": len(false)}


def run(job) -> tuple[str, str, dict]:
    name, kind, conf, split, data = job
    s = conf["splits"][split]
    rec = Archive(data / s["archive"]).record(name)
    c = conf["cases"][kind]
    fs, x, beats, flutter = rec.fs, rec.signals[:, conf["lead"]], rec.beats, rec.flutter
    if s["fs"] != fs:  # the development records are brought to the sampling rate of the held-out ones
        x = resample_poly(np.nan_to_num(x), round(s["fs"]), round(fs))
        beats = np.round(beats * s["fs"] / fs).astype(int)
        flutter = [(round(a * s["fs"] / fs), round(b * s["fs"] / fs)) for a, b in flutter]
        fs = float(s["fs"])
    x = x[: round(c.get("length_s", 1e9) * fs)]
    n = len(x)
    x, removed, noisy_parts = disturb(c, x, beats, fs, data, conf, split, name)
    cfg = Config.load(ROOT / "configs" / "detector_v2.json", fs=fs)
    tolerance, out = round(conf["tolerance_s"] * fs), {}
    long = [(a, b) for a, b in removed if (b - a) / fs > cfg.max_bridge_s]
    excluded = flutter + [(a, b + round(conf["relearn_s"] * fs)) for a, b in long]
    ref = beats[scored(beats, fs, n, conf["skip_s"], excluded)]
    for d in DETECTORS:
        t0 = time.perf_counter()
        res = process(cfg, x, round(conf["block_s"] * fs), d)
        seconds = time.perf_counter() - t0
        found = np.array([b.r for b in res.beats], int)
        det = found[scored(found, fs, n, conf["skip_s"], excluded)]
        m = match(ref, det, tolerance)
        err = np.array([(det[j] - ref[i]) / fs * 1000 for i, j in m.pairs])
        hr = heart_rate_error(ref, det, fs, n)
        delay = np.array([(b.decided - b.r) / fs * 1000 for b in res.beats])
        row = {
            "all": counts(ref, det, tolerance),
            "timing_abs_ms": float(np.abs(err).mean()) if len(err) else None,
            "heart_rate_mae_bpm": float(np.nanmean(np.abs(hr))) if np.isfinite(hr).any() else None,
            "delay_p99_ms": float(np.percentile(delay, 99)) if len(delay) else None,
            "real_time_factor": n / fs / seconds,
        }
        if long:
            row["beats_in_gaps"] = int(inside(found, long).sum())
        if noisy_parts:
            after = round(conf["recovery_s"] * fs)
            row["after_noise"] = counts(ref, det, tolerance, [(b, b + after) for _, b in noisy_parts if b < n])
        if d == DETECTORS[0]:
            # the rating of windows, by the old rule (first measure only) and by the new one
            use = [q for q in res.quality if scored(np.array([q.start]), fs, n, conf["skip_s"], excluded)[0]]
            for rule in ("old", "new"):
                good = [
                    (q.start, q.end)
                    for q in use
                    if (
                        q.label == "good"
                        if rule == "new"
                        else q.missing_share <= 0.1 and q.noise_ratio <= cfg.max_noise_ratio
                    )
                ]
                row[f"rating_{rule}"] = {
                    "windows": len(use),
                    "good": len(good),
                    "in_good": counts(ref, det, tolerance, good),
                }
            if noisy_parts:
                lab = np.array([q.label == "good" for q in use])
                noisy = inside(np.array([q.start for q in use]), noisy_parts)
                row["burst_rating"] = {
                    "noisy_windows": int(noisy.sum()),
                    "noisy_flagged": int((noisy & ~lab).sum()),
                    "quiet_windows": int((~noisy).sum()),
                    "quiet_flagged": int((~noisy & ~lab).sum()),
                }
        out[d] = row
    return name, kind, out


def pool(rows: dict[str, dict], d: str) -> dict:
    r = [x[d] for x in rows.values()]
    groups = [tuple(x["all"].values()) for x in r]
    tp, fn, fp = (int(v) for v in np.sum(groups, axis=0))
    known = lambda k: [x[k] for x in r if x[k] is not None]  # noqa: E731
    out: dict = {"records": len(r), "beats": tp + fn, "fn": fn, "fp": fp, **rates(tp, fn, fp),
                 "f1_interval95": bootstrap(groups, "f1"),
                 "f1_record_median": float(np.median([rates(*g)["f1"] for g in groups])),
                 "f1_worst_record": min((rates(*g)["f1"], n) for g, n in zip(groups, rows))[::-1],
                 "timing_abs_ms": float(np.mean(known("timing_abs_ms"))),
                 "heart_rate_mae_bpm": float(np.mean(known("heart_rate_mae_bpm"))),
                 "delay_p99_ms": float(np.median(known("delay_p99_ms"))),
                 "real_time_factor_min": min(x["real_time_factor"] for x in r)}  # fmt: skip
    if "beats_in_gaps" in r[0]:
        out["beats_in_gaps"] = sum(x["beats_in_gaps"] for x in r)
    if "after_noise" in r[0]:
        out["after_noise"] = rates(*np.sum([tuple(x["after_noise"].values()) for x in r], axis=0))
    for rule in ("old", "new"):
        if f"rating_{rule}" in r[0]:
            q = [x[f"rating_{rule}"] for x in r]
            c = np.sum([tuple(x["in_good"].values()) for x in q], axis=0)
            out[f"rating_{rule}"] = {"good_share": sum(x["good"] for x in q) / sum(x["windows"] for x in q),
                                     "beats_kept_share": int(c[0] + c[1]) / (tp + fn),
                                     "in_good": rates(*c)}  # fmt: skip
    if "burst_rating" in r[0]:
        b = {k: sum(x["burst_rating"][k] for x in r) for k in r[0]["burst_rating"]}
        out["burst_rating"] = {"sensitivity": b["noisy_flagged"] / b["noisy_windows"],
                               "specificity": 1 - b["quiet_flagged"] / b["quiet_windows"]}  # fmt: skip
    return out


def paired(rows: dict[str, dict], other: str) -> list[float]:
    """95 % interval of the F1 difference robust minus ``other``, whole patients drawn again."""
    a, b = (np.array([tuple(x[d]["all"].values()) for x in rows.values()]) for d in (DETECTORS[0], other))
    pick = np.random.default_rng(1).integers(0, len(a), (4000, len(a)))
    f1 = lambda g: 2 * g[..., 0] / (2 * g[..., 0] + g[..., 1] + g[..., 2])  # noqa: E731
    diff = f1(a[pick].sum(axis=1)) - f1(b[pick].sum(axis=1))
    return [float(v) for v in np.percentile(diff, [2.5, 97.5])]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--split", choices=["development", "heldout"], required=True)
    ap.add_argument("--cases", nargs="*")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    conf = json.loads((ROOT / "configs" / "noise_benchmark.json").read_text())
    jobs = [
        (n, k, conf, a.split, a.data_dir) for k in a.cases or conf["cases"] for n in conf["splits"][a.split]["records"]
    ]
    res: dict = {"split": a.split, "cases": {}}
    with ProcessPoolExecutor(a.workers) as ex:
        for name, kind, out in ex.map(run, jobs):
            res["cases"].setdefault(kind, {"records": {}})["records"][name] = out
    for k, c in res["cases"].items():
        c["pooled"] = {d: pool(c["records"], d) for d in DETECTORS}
        c["f1_difference_interval95"] = {d: paired(c["records"], d) for d in DETECTORS[1:]}
        p = c["pooled"]
        rating = {r: round(p["robust"][f"rating_{r}"]["good_share"], 2) for r in ("old", "new")}
        print(k.ljust(16), {d: round(p[d]["f1"], 4) for d in DETECTORS}, "good", rating, flush=True)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(res, indent=1, default=float) + "\n", newline="\n")


if __name__ == "__main__":
    main()
