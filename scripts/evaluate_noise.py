"""Check the criteria of docs/PROTOCOL_V2.md against a stored result.

python scripts/evaluate_noise.py results/noise_heldout.json --out results/noise_criteria.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

STRONG = ("muscle_6db", "muscle_3db", "muscle_0db", "electrode_6db", "electrode_3db", "electrode_0db")


def criteria(cases: dict) -> dict[str, dict]:
    p = {c: v["pooled"] for c, v in cases.items()}
    f1 = lambda c, d="robust": p[c][d]["f1"]  # noqa: E731
    base = {c: round(f1(c) - f1(c, "baseline"), 4) for c in STRONG}
    improved = {c: round(f1(c) - f1(c, "improved"), 4) for c in STRONG}
    good = {c: p[c]["robust"]["rating_new"]["good_share"] for c in ("clean", "muscle_0db", "electrode_0db")}
    inside = {c: p[c]["robust"]["rating_new"]["in_good"]["f1"] for c in ("muscle_0db", "electrode_0db")}
    burst = p["bursts"]["robust"]
    clean, before = p["clean"]["robust"], f1("clean", "improved")
    checks = {
        "N1": (min(base.values()) >= -0.005, base),
        "N2": (min(improved.values()) >= 0.0 and sum(improved.values()) / len(STRONG) >= 0.01, improved),
        "N3": (f1("clean") >= 0.98 and clean["f1"] >= before - 0.003, [clean["f1"], before]),
        "N4": (f1("dropouts") >= 0.97 and p["dropouts"]["robust"]["beats_in_gaps"] == 0,
               [f1("dropouts"), p["dropouts"]["robust"]["beats_in_gaps"]]),
        "N5": (min(f1("mains_50hz"), f1("mains_60hz"), f1("wander_0db")) >= 0.97,
               [f1("mains_50hz"), f1("mains_60hz"), f1("wander_0db")]),
        "N6": (good["clean"] >= 0.90 and max(good["muscle_0db"], good["electrode_0db"]) <= 0.40, good),
        "N7": (min(inside.values()) >= 0.95, inside),
        "N8": (burst["burst_rating"]["sensitivity"] >= 0.80 and burst["burst_rating"]["specificity"] >= 0.90,
               burst["burst_rating"]),
        "N9": (burst["after_noise"]["f1"] >= 0.97, burst["after_noise"]["f1"]),
        "N10": (clean["delay_p99_ms"] <= 350, clean["delay_p99_ms"]),
    }  # fmt: skip
    return {k: {"met": bool(met), "value": value} for k, (met, value) in checks.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("result", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    out = criteria(json.loads(a.result.read_text(encoding="utf-8"))["cases"])
    if a.out:
        a.out.write_text(json.dumps(out, indent=1) + "\n", newline="\n", encoding="utf-8")
    for k, v in out.items():
        print(k, "met" if v["met"] else "MISSED", v["value"])


if __name__ == "__main__":
    main()
