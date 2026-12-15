"""Pick separate development sites for the red-blue candidate (v1).

    .venv/bin/python scripts/red_blue_development_sites.py

Development sites must not overlap the data that will judge the candidate.
From the dated-coverage screen this takes segments that are:
  * screen candidates (one dated reference footprint covers the buffer,
    a catalogued Sentinel-2 scene within 3 days),
  * dated 2021-2024 (2025 stays out of development and mapper selection),
  * not previously used or screened (the USED lists in
    reference_representativeness.py, which include the six evaluation sites,
    Batha s0150/s0154 and Salwa s0010/s0020/s0030/s0050/s0120),
  * not drawn in the stage-1 probability sample (kept for independent
    evaluation),
and draws 10 per corridor, stratified by reference date (proportional, at
least one per date where possible), seed 20261216. The list is a plan:
each site still needs registration, footprint checks and blind labels before
it can be used, and the labels are development data, never scored as
evaluation.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reference_representativeness import USED  # noqa: E402

BASE = ROOT / "outputs/review/reference_validation"
OUT = BASE / "red_blue_development"
SEED, PER_CORRIDOR = 20261216, 10


def candidates(screen: pd.DataFrame, drawn: set[str]) -> pd.DataFrame:
    frame = screen[screen.status == "candidate"].copy()
    frame["corridor_id"] = frame.segment_id.str.rsplit("-", n=1).str[0]
    frame["number"] = frame.segment_id.str[-4:].astype(int)
    frame["reference_year"] = frame.reference_date.astype(str).str[:4].astype(int)
    keep = (frame.reference_year <= 2024) & ~frame.apply(lambda r: r.number in USED[r.corridor_id], axis=1) \
        & ~frame.segment_id.isin(drawn)
    return frame[keep]


def draw(frame: pd.DataFrame, n: int, rng: np.random.Generator) -> pd.DataFrame:
    picks = []
    sizes = frame.groupby("reference_date").size()
    alloc = np.maximum(1, np.floor(n * sizes / sizes.sum())).astype(int)
    while alloc.sum() > n:
        alloc[alloc.idxmax()] -= 1
    while alloc.sum() < n and (alloc < sizes).any():
        alloc[(sizes - alloc).idxmax()] += 1
    for date, k in alloc.items():
        g = frame[frame.reference_date == date]
        picks.append(g.iloc[rng.choice(len(g), size=min(k, len(g)), replace=False)])
    return pd.concat(picks)


def main() -> int:
    screen = pd.read_csv(BASE / "site_screen/dated_coverage.csv")
    drawn = set(pd.read_csv(BASE / "representativeness/stage1_segments.csv").segment_id)
    rng = np.random.default_rng(SEED)
    frame = candidates(screen, drawn)
    chosen = pd.concat([draw(g, PER_CORRIDOR, rng) for _, g in frame.groupby("corridor_id")])
    OUT.mkdir(parents=True, exist_ok=True)
    chosen.drop(columns=["number"]).sort_values("segment_id").to_csv(OUT / "development_sites.csv", index=False)
    summary = {"seed": SEED, "status": "plan; sites need registration and blind development labels",
               "available": frame.groupby("corridor_id").size().to_dict(),
               "chosen": chosen.groupby(["corridor_id", "reference_year"]).size().unstack(fill_value=0).to_dict("index"),
               "excluded": ["2025 reference dates", "USED lists (evaluation, development and screened segments)",
                            "stage-1 probability sample"],
               "target_surfaces": ["gravel", "bright compact soil", "shrub-dotted sand", "sabkha or salt flat",
                                   "aeolian sand", "asphalt or built"],
               "segments": sorted(chosen.segment_id)}
    (OUT / "development_sites.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
