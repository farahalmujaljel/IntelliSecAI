"""Brightness of fixed surfaces through the 2021 scenes, against Sun zenith.

    .venv/bin/python scripts/stable_surface_illumination.py

Two registered reference sites lie inside Salwa buffers that the 2021
per-scene windows cover: s0129 (gravel and sand cells) and s0143 (gravel,
paved/roofed yard and sand cells). For every validated 2021 scene this reads
the exact L2A reflectance of those cells, so the same ground is followed
through the year. If quarter-to-quarter changes in mapped sand were sand
movement, gravel and paved cells would keep their brightness; if they follow
Sun zenith as well, the brightness signal is at least partly illumination or
another scene-wide effect.

The cells' surface identity comes from technical labels made on 2024-2025
reference images, used here only to pick fixed ground. Surfaces could have
differed in 2021; that caveat is recorded. Nothing here is used to change
the frozen mapper, and these cells must not be used to fit any correction
that is later evaluated on the same labels.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.cog_archive import segment_grid  # noqa: E402
from mheel.imagery import DEFAULT_VALID_SCL  # noqa: E402

SITES = ROOT / "outputs/review/reference_validation/sites"
RUNS = ROOT / "outputs/satellite/cog_archive_review/_runs/ahsa_salwa"
META = ROOT / "outputs/review/target_validation_provisional/temporal_reliability/scene_metadata_cache.json"
OUT = ROOT / "outputs/review/target_validation_provisional/temporal_reliability/stable_surfaces_salwa_2021"
THRESHOLD = 0.505116656422615


def surface(rationale: str, label: str) -> str:
    text = rationale.lower()
    if label == "sand":
        return "sand"
    if any(w in text for w in ("asphalt", "paved", "roof", "yard")):
        return "built_or_paved"
    return "gravel" if "gravel" in text else "other"


def main() -> int:
    buffers = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id").geometry
    meta = json.loads(META.read_text())
    rows = []
    for site in ("ahsa_salwa-s0129", "ahsa_salwa-s0143"):
        labels = pd.read_csv(SITES / site / "blind_labels.csv")
        cells = pd.read_csv(SITES / site / "candidate_cells.csv").merge(labels[["cell_id", "binary_label", "rationale"]], on="cell_id")
        cells = cells[cells.binary_label != "uncertain"].copy()
        cells["surface"] = [surface(r, l) for r, l in zip(cells.rationale, cells.binary_label)]
        grid = segment_grid(buffers[site])
        transform = grid["transform"]
        cells["grow"] = ((transform.f - cells.y_centre) / 10).astype(int)
        cells["gcol"] = ((cells.x_centre - transform.c) / 10).astype(int)
        for quarter in ("2021Q1", "2021Q2", "2021Q3", "2021Q4"):
            run = json.loads((RUNS / f"{quarter}.json").read_text())
            windows = ROOT / run["scene_windows"]
            for scene in run["scenes"]:
                if scene.get("status") != "validated":
                    continue
                with np.load(windows / f"{scene['scene_id']}.npz") as data:
                    if f"{site}__dn" not in data.files:
                        continue
                    dn, scl = data[f"{site}__dn"], data[f"{site}__scl"]
                a = scene["assets"]["B04_10m"]
                refl = (dn.astype("float32") + a["boa_offset"]) / a["boa_quantification"]
                for cell in cells.itertuples():
                    r, c = cell.grow, cell.gcol
                    ok = np.isin(scl[r, c], list(DEFAULT_VALID_SCL)) and (dn[:, r, c] != 0).all()
                    if not ok:
                        continue
                    info = meta.get(scene["scene_id"], {})
                    rows.append({"site": site, "cell_id": cell.cell_id, "surface": cell.surface, "quarter": quarter,
                                 "scene_id": scene["scene_id"], "date": scene["acquisition_utc"][:10],
                                 "solar_zenith": 90 - info["sun_elevation"] if info.get("sun_elevation") is not None else np.nan,
                                 "brightness": float(refl[:, r, c].mean())})
    frame = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT / "cell_scene_brightness.csv", index=False)
    per_scene = frame.groupby(["site", "surface", "scene_id", "quarter", "solar_zenith"]).brightness.median().reset_index()
    summary = {"status": "diagnostic; surfaces identified from 2024-2025 technical labels",
               "cells": frame.groupby(["site", "surface"]).cell_id.nunique().to_dict(),
               "scenes": int(frame.scene_id.nunique()), "groups": {}}
    for (site, surf), g in per_scene.groupby(["site", "surface"]):
        cell_q = frame[(frame.site == site) & (frame.surface == surf)].groupby(["cell_id", "quarter"]).brightness.median().unstack()
        q = g.groupby("quarter").brightness.median()
        summary["groups"][f"{site}:{surf}"] = {
            "cells": int(cell_q.shape[0]), "scene_values": len(g),
            "quarter_median_brightness": {k: float(v) for k, v in q.items()},
            "q4_over_q3": float(q["2021Q4"] / q["2021Q3"]) if {"2021Q3", "2021Q4"} <= set(q.index) else None,
            "q2_over_q1": float(q["2021Q2"] / q["2021Q1"]) if {"2021Q1", "2021Q2"} <= set(q.index) else None,
            "spearman_brightness_vs_solar_zenith": float(g.brightness.corr(g.solar_zenith, method="spearman")),
            "cells_crossing_threshold_between_quarters": int(((cell_q >= THRESHOLD).any(axis=1) & (cell_q < THRESHOLD).any(axis=1)).sum()),
        }
    (OUT / "summary.json").write_text(json.dumps({**summary, "cells": {f"{k[0]}:{k[1]}": v for k, v in summary["cells"].items()}},
                                                 indent=2) + "\n")
    for key, value in summary["groups"].items():
        print(key, json.dumps(value))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
