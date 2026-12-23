"""Figures of the second protocol.

python scripts/plot_noise.py cases results/noise_heldout.json --out docs/figures/noise_cases.png
python scripts/plot_noise.py signal --data-dir data --out docs/figures/clean_and_noisy.png
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from run_benchmark import ROOT
from run_noise_benchmark import disturb

from ecgval.config import Config
from ecgval.evaluate import match
from ecgval.records import Archive
from ecgval.stream import process

INK, GREY, BLUE, ORANGE = "#15181b", "#6b7580", "#2c4bd1", "#c8620a"
STYLE = {
    "baseline": (GREY, "s", "simple baseline"),
    "improved": (ORANGE, "o", "improved, version 1.0"),
    "robust": (BLUE, "D", "robust, version 1.1"),
}
DB = (12, 6, 3, 0, -3)
plt.rcParams.update(
    {"font.size": 11, "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left"}
)


def cases(path: Path):
    """Above the F1, below the difference to the baseline, because the lines above are almost on top of each other."""
    res = json.loads(path.read_text(encoding="utf-8"))["cases"]
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), sharex=True, sharey="row", layout="constrained")
    x = np.arange(len(DB))
    for col, kind in enumerate(("muscle", "electrode")):
        c = [res[f"{kind}_{db}db"] for db in DB]
        f1 = {d: np.array([k["pooled"][d]["f1"] for k in c]) for d in STYLE}
        for d, (color, marker, label) in STYLE.items():
            axes[0, col].plot(x, f1[d], color=color, marker=marker, lw=2, label=label)
            if d == "improved":
                axes[1, col].plot(x, 100 * (f1[d] - f1["baseline"]), color=color, marker=marker, lw=2)
        color, marker, _ = STYLE["robust"]
        y = 100 * (f1["robust"] - f1["baseline"])
        lo, hi = 100 * np.array([k["f1_difference_interval95"]["baseline"] for k in c]).T
        axes[1, col].errorbar(x, y, [y - lo, hi - y], color=color, marker=marker, lw=2, elinewidth=1.2, capsize=3)
        axes[1, col].axhline(0, color=GREY, lw=2)
        axes[0, col].set_title(f"{kind.capitalize()} noise")
        axes[1, col].set(xticks=x, xticklabels=[f"{db} dB" for db in DB], xlabel="Signal to noise")
    for ax in axes.flat:
        ax.grid(axis="y", color="#e3e7ea")
        ax.set_axisbelow(True)
    axes[0, 0].set_ylabel("F1 of the beats")
    axes[1, 0].set_ylabel("Difference to the baseline\nin percentage points")
    axes[0, 0].legend(frameon=False, loc="lower left")
    axes[1, 0].text(1.9, 0.1, "simple baseline", color=GREY, fontsize=10)
    n = res["clean"]["pooled"]["robust"]["records"]
    note = f"{n} recordings, recorded noise added by calculation. Bars: 95 % interval of the difference over patients."
    fig.supxlabel(note, fontsize=9)
    return fig


def signal(data: Path, name: str, start: float, length: float):
    """The same seconds of a held-out record, clean and with electrode noise at 0 dB, with the beats of the detector."""
    conf = json.loads((ROOT / "configs" / "noise_benchmark.json").read_text())
    rec = Archive(data / conf["splits"]["heldout"]["archive"]).record(name)
    fs = rec.fs
    x = rec.signals[: round(600 * fs), conf["lead"]]
    noisy, _, _ = disturb(conf["cases"]["electrode_0db"], x, rec.beats, fs, data, conf, "heldout", name)
    cfg = Config.load(ROOT / "configs" / "detector_v2.json", fs=fs)
    a, b = round(start * fs), round((start + length) * fs)
    fig, axes = plt.subplots(2, 1, figsize=(10, 5.4), sharex=True, layout="constrained")
    for ax, y, title in zip(axes, (x, noisy), ("Clean recording", "Electrode noise added, 0 dB")):
        found = np.array([q.r for q in process(cfg, y, round(conf["block_s"] * fs), "robust").beats], int)
        ref = rec.beats[rec.beats < len(x)]
        m = match(ref, found, round(conf["tolerance_s"] * fs))
        ax.plot(np.arange(a, b) / fs, y[a:b], color=INK, lw=0.9)
        top = float(np.nanmax(y[a:b]))
        for idx, color, marker, label in (
            (np.array([found[j] for _, j in m.pairs]), BLUE, "v", "found"),
            (ref[m.missed], ORANGE, "x", "missed"),
            (found[m.false], ORANGE, "^", "false"),
        ):
            t = idx[(idx >= a) & (idx < b)] / fs if len(idx) else np.array([])
            ax.plot(t, np.full(len(t), top * 1.12), marker, color=color, ms=8, ls="", label=f"{label}: {len(t)}")
        ax.set(title=title, ylabel="mV", ylim=(None, top * 1.3))
        ax.legend(frameon=False, ncols=3, loc="lower right", bbox_to_anchor=(1, 1))
    axes[1].set_xlabel("Time in s")
    fig.supxlabel(
        f"Record {name}, MIT-BIH Supraventricular Arrhythmia Database, noise: MIT-BIH Noise Stress Test Database",
        fontsize=9,
    )
    return fig


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["cases", "signal"])
    ap.add_argument("result", type=Path, nargs="?")
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--record", default="800")
    ap.add_argument("--start", type=float, default=300)
    ap.add_argument("--length", type=float, default=10)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    fig = cases(a.result) if a.what == "cases" else signal(a.data_dir, a.record, a.start, a.length)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=130)


if __name__ == "__main__":
    main()
