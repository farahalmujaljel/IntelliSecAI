"""Draft IEEE figures from the verified validation outputs (provisional diagnostics).

    .venv/bin/python scripts/paper_validation_figures.py

Fig. V1 per-site share of technical reference cells classified correctly by the
existing rule and the frozen brightness-gap candidate.
Fig. V2 Salwa 2021: segment sand percent by quarter, Sun zenith of the scenes,
and the quarter-to-quarter brightness ratio by surface brightness.
Both figures are labelled provisional: the labels are technical, single annotator.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "outputs/review/reference_validation/mapper_evaluation/technical"
TEMP = ROOT / "outputs/review/target_validation_provisional/temporal_reliability/ahsa_salwa_2021"
OUT = ROOT / "outputs/review/reference_validation/paper_figures"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True})


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)


def site_figure() -> None:
    cells = pd.read_csv(EVAL / "cell_predictions.csv")
    cells = cells[cells.mapper.isin(["existing_rule", "brightness_gap"])]
    cells["correct"] = cells.reference == cells.prediction
    order = sorted(cells.site.unique(), key=lambda s: (s.split("-")[0], s))
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.6), sharey=True)
    for ax, cls, title in ((axes[0], "sand", "Sand cells (recall)"), (axes[1], "non-sand", "Non-sand cells (specificity)")):
        sub = cells[cells.reference == cls]
        for offset, mapper, colour, label in ((-0.12, "existing_rule", ORANGE, "Existing rule"),
                                              (0.12, "brightness_gap", BLUE, "Brightness gap (frozen)")):
            share = sub[sub.mapper == mapper].groupby("site").correct.agg(["mean", "size"]).reindex(order)
            ys = [i + offset for i in range(len(order))]
            ax.scatter(share["mean"] * 100, ys, s=28, color=colour, edgecolor="white", linewidth=1.2, zorder=3, label=label)
        n = sub[sub.mapper == "brightness_gap"].groupby("site").size().reindex(order)
        for i, value in enumerate(n):
            ax.text(103, i, "n=0" if pd.isna(value) else f"n={int(value)}", va="center", fontsize=7, color=MUTED)
        ax.set_xlim(-3, 112)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xlabel("Cells classified correctly (%)")
        ax.set_title(title, fontsize=8, color=INK, loc="left")
    axes[0].set_yticks(range(len(order)))
    axes[0].set_yticklabels([s.replace("ahsa_salwa-", "Salwa ").replace("batha_haradh-", "Batha ") for s in order])
    axes[0].invert_yaxis()
    axes[1].legend(loc="lower left", frameon=False, fontsize=7)
    fig.suptitle("Provisional: 185 technical labels, one annotator, six targeted sites", fontsize=7, color=MUTED, x=0.01,
                 ha="left", y=1.02)
    save(fig, "fig_v1_site_accuracy")


def temporal_figure() -> None:
    frame = pd.read_csv(TEMP / "segment_quarter.csv")
    scenes = pd.read_csv(TEMP / "scene_brightness.csv", parse_dates=["acquisition_utc"])
    summary = json.loads((TEMP / "summary.json").read_text())
    quarters = sorted(frame.quarter.unique())
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.4))
    ax = axes[0]
    q = frame.groupby("quarter").brightness_gap_pct
    ax.fill_between(range(len(quarters)), q.quantile(0.25), q.quantile(0.75), color=BLUE, alpha=0.18, linewidth=0)
    ax.plot(range(len(quarters)), q.median(), color=BLUE, linewidth=2, marker="o", markersize=5,
            markeredgecolor="white")
    ax.set_xticks(range(len(quarters)))
    ax.set_xticklabels([x[-2:] for x in quarters])
    ax.set_ylabel("Mapped sand (% of buffer)")
    ax.set_title("(a) Segment median and IQR", fontsize=8, loc="left")
    ax = axes[1]
    s = scenes.dropna(subset=["solar_zenith"]).drop_duplicates("acquisition_utc")
    ax.scatter(s.acquisition_utc, s.solar_zenith, s=8, color=ORANGE, linewidth=0)
    ax.set_ylabel("Sun zenith (deg)")
    ax.set_title("(b) Scenes, 2021", fontsize=8, loc="left")
    ax.tick_params(axis="x", labelrotation=0)
    ax.set_xticks(pd.to_datetime(["2021-02-15", "2021-05-15", "2021-08-15", "2021-11-15"]))
    ax.set_xticklabels(["Q1", "Q2", "Q3", "Q4"])
    ax = axes[2]
    pix = summary["pixel_level"]
    labels = list(pix)
    strata = [("dark_<0.45", AQUA, "dark < 0.45"), ("mid_0.45-0.55", BLUE, "mid"), ("bright_>=0.55", ORANGE, "bright ≥ 0.55")]
    width = 0.25
    for k, (key, colour, name) in enumerate(strata):
        values = [pix[t]["median_ratio_by_brightness_stratum"][key] - 1 for t in labels]
        ax.bar([i + (k - 1) * (width + 0.02) for i in range(len(labels))], [v * 100 for v in values], width,
               color=colour, label=name)
    ax.axhline(0, color=MUTED, linewidth=0.8)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([t.replace("2021", "").replace("->", "→") for t in labels])
    ax.set_ylabel("Brightness change (%)")
    ax.set_title("(c) By surface brightness", fontsize=8, loc="left")
    ax.legend(frameon=False, fontsize=6.5, loc="upper right")
    fig.tight_layout()
    save(fig, "fig_v2_salwa_2021_seasonality")


if __name__ == "__main__":
    site_figure()
    temporal_figure()
    print(sorted(p.name for p in OUT.iterdir()))
