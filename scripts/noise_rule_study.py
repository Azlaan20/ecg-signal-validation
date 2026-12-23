"""Would another rule for "this signal is noisy" avoid the missed limit N2? Development recordings only, 10 min each.

    python scripts/noise_rule_study.py --out results/noise_rule_study.json

The robust detector calls a stretch noisy if the median of its candidate peaks is high. The variants also ask that
a low quantile of the peaks is high too, because a patient with wide beats has a high median but still quiet gaps.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import run_noise_benchmark as bench

from ecgval import stream
from ecgval.detect import RobustDetector

CASES = ("muscle_6db", "muscle_3db", "muscle_0db", "electrode_6db", "electrode_3db", "electrode_0db", "clean")
RULES = ((0.2, 0.03), (0.2, 0.045), (0.2, 0.06), (0.3, 0.05), (0.3, 0.07), (0.3, 0.09))


def variant(quantile: float, share: float) -> type[RobustDetector]:
    class Variant(RobustDetector):
        def noisy(self, k: int) -> bool:
            part = self._recent(k)
            return super().noisy(k) and float(np.quantile(part, quantile)) > share * float(part.max())

    return Variant


VARIANTS = {f"quantile {q}, share {s}": variant(q, s) for q, s in RULES}


def run(job) -> tuple[str, str, dict]:
    stream.DETECTORS.update(VARIANTS)
    bench.DETECTORS = ("robust", "improved", "baseline", *VARIANTS)
    name, case, out = bench.run(job)
    return name, case, {d: {k: int(out[d]["all"][k]) for k in ("tp", "fn", "fp")} for d in out}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=bench.ROOT / "data")
    ap.add_argument("--cases", nargs="*", default=CASES)
    ap.add_argument("--records", nargs="*", help="default: all development recordings")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    conf = json.loads((bench.ROOT / "configs" / "noise_benchmark.json").read_text())
    conf["cases"] = {k: dict(v, length_s=min(600, v.get("length_s", 600))) for k, v in conf["cases"].items()}
    records = a.records or conf["splits"]["development"]["records"]
    rows: dict = {c: {} for c in a.cases}
    with ProcessPoolExecutor(a.workers) as pool:
        for n, c, r in pool.map(run, [(n, c, conf, "development", a.data_dir) for c in a.cases for n in records]):
            rows[c][n] = r
    f1 = {}
    for c, r in rows.items():
        s = {d: [sum(x[d][k] for x in r.values()) for k in ("tp", "fn", "fp")] for d in next(iter(r.values()))}
        f1[c] = {d: round(2 * tp / (2 * tp + fn + fp), 4) for d, (tp, fn, fp) in s.items()}
        print(c, f1[c])
    if a.out:
        a.out.write_text(json.dumps({"f1": f1, "recordings": rows}, indent=1) + "\n", newline="\n")


if __name__ == "__main__":
    main()
