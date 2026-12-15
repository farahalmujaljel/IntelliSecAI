"""Review the provisional two-stage sample and write the reviewing plan.

    .venv/bin/python scripts/representative_sample_plan.py [--anchors <csv with segment_id or lon/lat>]

The registered stage-1 draw (seed 20261215) is not redrawn. This script:
  * gives each drawn segment a role. Reference dates 2021-2024 are
    "selection-eligible": they may inform which mapper is chosen. 2025 dates
    are "confirmatory": the forecast test year must stay out of mapper
    selection, so those cells are labelled with everyone else but scored only
    once, after the final mapper is frozen.
  * checks the frame against the corridors: the frame holds only segments
    whose buffer one dated reference footprint covers, so results describe
    that frame, not every segment.
  * marks overlap with Farah's annotation anchors without removing anything.
    Removing anchor segments from the frame would leave the population near
    them unsampled; instead overlapping segments reuse the anchor's
    registration work, and the cells are still drawn by stage 2.
  * writes the reviewing workload, using stated planning assumptions.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "outputs/review/reference_validation/representativeness"
CELLS_PER_CLASS = 5
ASSUMPTIONS = {"cells_per_segment_max": 2 * CELLS_PER_CLASS, "reviewers": 2,
               "adjudication_share_planning": 0.15,
               "note": "time per cell and per registration are not measured yet; record them in the pilot"}


def anchor_segments(path: Path, buffers) -> set[str]:
    table = pd.read_csv(path)
    if "segment_id" in table:
        return set(table.segment_id.dropna())
    lon = next(c for c in table if c.lower() in ("longitude", "lon", "x"))
    lat = next(c for c in table if c.lower() in ("latitude", "lat", "y"))
    pts = gpd.GeoDataFrame(table, geometry=gpd.points_from_xy(table[lon], table[lat]), crs=4326).to_crs(32639)
    joined = gpd.sjoin(pts, buffers.reset_index()[["segment_id", "geometry"]], predicate="within")
    return set(joined.segment_id)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--anchors")
    a = ap.parse_args()
    design = json.loads((R / "sampling_design.json").read_text())
    stage1 = pd.read_csv(R / "stage1_segments.csv")
    buffers = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="buffers_200m")
    totals = buffers.segment_id.str.split("-").str[0].value_counts().to_dict()
    stage1["reference_year"] = stage1.stratum_reference_date.str[:4].astype(int)
    stage1["role"] = stage1.reference_year.map(lambda y: "confirmatory_2025" if y == 2025 else "selection_eligible")
    anchors = anchor_segments(Path(a.anchors), buffers) if a.anchors else set()
    stage1["anchor_overlap"] = stage1.segment_id.isin(anchors) if a.anchors else None
    stage1.to_csv(R / "stage1_segments_roles.csv", index=False)
    frame = design["frame_size_after_exclusions"]
    plan = {
        "seed": design["seed"], "redrawn": False,
        "frame_coverage": {c: {"frame_segments": frame[c], "corridor_segments": int(totals[c]),
                               "share": round(frame[c] / totals[c], 3)} for c in frame},
        "roles": stage1.groupby(["corridor_id", "role"]).size().unstack(fill_value=0).to_dict("index"),
        "cells_max": {"all": int(len(stage1) * ASSUMPTIONS["cells_per_segment_max"]),
                      "selection_eligible": int((stage1.role == "selection_eligible").sum() * ASSUMPTIONS["cells_per_segment_max"]),
                      "confirmatory_2025": int((stage1.role == "confirmatory_2025").sum() * ASSUMPTIONS["cells_per_segment_max"])},
        "registrations_needed": int(len(stage1)) - (int(stage1.anchor_overlap.sum()) if a.anchors else 0),
        "anchors": {"file": a.anchors, "segments": len(anchors),
                    "overlapping_drawn_segments": int(stage1.anchor_overlap.sum()) if a.anchors else None,
                    "rule": "keep in frame; reuse registration; draw cells by stage 2"} if a.anchors else
                   {"file": None, "status": "Farah's 60 anchors not yet on this device"},
        "workload": {**ASSUMPTIONS,
                     "labels_per_reviewer_max": int(len(stage1) * ASSUMPTIONS["cells_per_segment_max"]),
                     "adjudications_planning": int(round(len(stage1) * ASSUMPTIONS["cells_per_segment_max"] *
                                                         ASSUMPTIONS["adjudication_share_planning"]))},
        "changes_to_design": [
            "2025-dated segments become a confirmatory set scored once after the final mapper freeze",
            "Farah's anchors no longer remove segments from the frame (was: --exclude-csv redraw)",
            "seed and stage-1 draw unchanged",
        ],
        "status": "proposal; needs methods-lead approval before any cell is drawn or labelled",
    }
    (R / "sample_plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    print(json.dumps(plan, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
