"""Write docs/RESULTS.md from the stored results. With --check: fail if the file is out of date.

python scripts/tables.py [--check]
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def noise(name: str) -> str:
    kind, _, db = name.partition("_")
    return f"{kind}, {db[:-2]} dB" if db else kind


def table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(r) + " |" for r in (head, ["---"] * len(head), *rows)] + [""]


def text(res: dict, crit: dict) -> str:
    met = sum(c["met"] for c in crit.values())
    out = [
        "# Results on the held-out records",
        "",
        "Made by `python scripts/tables.py` from `results/`. Definitions: [PROTOCOL.md](PROTOCOL.md).",
        "",
    ]
    out += [f"**{met} of {len(crit)} criteria met.** Criteria: `results/criteria.json`.", "", "## All cases", ""]
    rows = []
    for name, c in res["cases"].items():
        for d in ("improved", "baseline"):
            p = c["pooled"][d]
            lo, hi = p["interval95"]["f1"]
            rows.append(
                [
                    noise(name),
                    d,
                    f"{p['sensitivity']:.4f}",
                    f"{p['ppv']:.4f}",
                    f"{p['f1']:.4f}",
                    f"{lo:.4f} to {hi:.4f}",
                    str(p["fn"]),
                    str(p["fp"]),
                    f"{p['timing_mean_abs_ms']:.1f}",
                    f"{p['heart_rate_mae_bpm']:.2f}",
                    f"{p['quality_good_share']:.2f}",
                ]
            )
    out += table(
        [
            "Case",
            "Detector",
            "Sensitivity",
            "Positive predictive value",
            "F1",
            "95 % interval",
            "Missed",
            "False",
            "Timing error [ms]",
            "Heart rate error [1/min]",
            "Rated good",
        ],
        rows,
    )
    out += [
        "## Each record, clean signal",
        "",
        "*Annotated:* beats marked by cardiologists. *Missed:* annotated beats without a detection. *False:* detections without a beat.",
        "",
    ]
    rows = []
    for name, r in sorted(res["cases"]["clean"]["records"].items()):
        i, b = r["improved"], r["baseline"]
        rows.append(
            [
                name,
                r["lead"],
                str(i["reference"]),
                str(i["tp"]),
                str(i["fn"]),
                str(i["fp"]),
                f"{i['f1']:.4f}",
                str(b["fn"]),
                str(b["fp"]),
                f"{b['f1']:.4f}",
                f"{i['timing_error_ms']['mean_abs']:.1f}",
                f"{i['heart_rate_mae_bpm']:.2f}",
            ]
        )
    out += table(
        [
            "Record",
            "Lead",
            "Annotated",
            "Matched",
            "Missed",
            "False",
            "F1",
            "Baseline: missed",
            "false",
            "F1",
            "Timing error [ms]",
            "Heart rate error [1/min]",
        ],
        rows,
    )
    return "\n".join(out)


def second(res: dict, crit: dict) -> str:
    """The second protocol: strong noise on another database."""
    met = sum(c["met"] for c in crit.values())
    n = res["cases"]["clean"]["pooled"]["robust"]
    out = [
        "",
        "# Second protocol: strong noise, 78 recordings of another database",
        "",
        "Definitions: [PROTOCOL_V2.md](PROTOCOL_V2.md). Scored once.",
        "",
        f"**{met} of {len(crit)} criteria met.** Criteria: `results/noise_criteria.json`. "
        f"Clean signal: {n['records']} recordings, {n['beats']:,} beats.",
        "",
        "F1 with its 95 % interval over patients. *Difference:* robust minus baseline, both on the same patients.",
        "",
    ]
    rows = []
    for name, c in res["cases"].items():
        p = c["pooled"]
        f1 = [f"{p[d]['f1']:.4f} ({p[d]['f1_interval95'][0]:.3f} to {p[d]['f1_interval95'][1]:.3f})" for d in p]
        lo, hi = c["f1_difference_interval95"]["baseline"]
        r = p["robust"]["rating_new"]
        rows.append(
            [
                noise(name).replace("_", " "),
                *f1,
                f"{p['robust']['f1'] - p['baseline']['f1']:+.4f} ({lo:+.3f} to {hi:+.3f})",
                f"{r['good_share']:.2f}",
                f"{r['in_good']['f1']:.4f}",
            ]
        )
    head = ["Case", "Robust (1.1)", "Improved (1.0)", "Baseline", "Difference", "Windows rated good", "F1 inside them"]
    return "\n".join(out + table(head, rows))


def main() -> None:
    load = lambda f: json.loads((ROOT / "results" / f).read_text(encoding="utf-8"))
    new, path = text(load("heldout.json"), load("criteria.json")), ROOT / "docs" / "RESULTS.md"
    new += second(load("noise_heldout.json"), load("noise_criteria.json"))
    if "--check" in sys.argv:
        sys.exit(0 if path.read_text(encoding="utf-8") == new else "docs/RESULTS.md is out of date")
    path.write_text(new, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
