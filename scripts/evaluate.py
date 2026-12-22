"""Compare a benchmark result with the acceptance criteria in configs/benchmark.json.

python scripts/evaluate.py results/heldout.json --out results/criteria.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def criteria(res: dict, lim: dict) -> dict[str, dict]:
    new = {k: c["pooled"]["improved"] for k, c in res["cases"].items()}
    old = {k: c["pooled"]["baseline"] for k, c in res["cases"].items()}
    clean = new["clean"]
    gaps = [r["improved"] for r in res["cases"]["dropouts"]["records"].values()]
    f1 = {k: v["f1"] for k, v in new.items()}
    out = {
        "E1": (
            clean["sensitivity"] >= lim["clean_sensitivity"] and clean["ppv"] >= lim["clean_ppv"],
            {"sensitivity": clean["sensitivity"], "ppv": clean["ppv"]},
        ),
        "E2": (
            clean["interval95"]["f1"][0] >= lim["clean_f1_interval_low"],
            {"f1": clean["f1"], "interval95": clean["interval95"]["f1"]},
        ),
        "E3": (clean["timing_mean_abs_ms"] <= lim["timing_ms"], {"mean_abs_ms": clean["timing_mean_abs_ms"]}),
        "E4": (clean["heart_rate_mae_bpm"] <= lim["heart_rate_bpm"], {"mae_bpm": clean["heart_rate_mae_bpm"]}),
        "E5": (clean["delay_p99_ms"] <= lim["delay_p99_ms"], {"p99_ms": clean["delay_p99_ms"]}),
        "E6": (clean["f1"] >= old["clean"]["f1"], {"improved": clean["f1"], "baseline": old["clean"]["f1"]}),
        "E7": (
            all(f1[k] >= v for k, v in lim["noise_f1"].items()),
            {k: f1[k] for k in lim["noise_f1"]},
        ),
        "E8": (f1["mains"] >= lim["mains_f1"], {"f1": f1["mains"]}),
        "E9": (
            f1["dropouts"] >= lim["dropouts_f1"] and sum(g["beats_in_gaps"] for g in gaps) == 0,
            {"f1": f1["dropouts"], "beats_in_gaps": sum(g["beats_in_gaps"] for g in gaps)},
        ),
        "E10": (
            clean["runtime_real_time_factor_min"] >= lim["real_time_factor"],
            {"slowest_record": clean["runtime_real_time_factor_min"]},
        ),
        "E11": (
            clean["quality_good_share"] >= lim["clean_good_share"]
            and max(new[k]["quality_good_share"] for k in ("muscle_0db", "electrode_0db"))
            <= lim["strong_noise_good_share"],
            {k: new[k]["quality_good_share"] for k in ("clean", "muscle_0db", "electrode_0db")},
        ),
    }
    return {k: {"met": bool(met), **values} for k, (met, values) in out.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("result", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    limits = json.loads((ROOT / "configs" / "benchmark.json").read_text())["limits"]
    out = criteria(json.loads(a.result.read_text()), limits)
    text = json.dumps(out, indent=1)
    if a.out:
        a.out.write_text(text + "\n", newline="\n")
    print(text)
    print(f"{sum(c['met'] for c in out.values())} of {len(out)} criteria met")


if __name__ == "__main__":
    main()
