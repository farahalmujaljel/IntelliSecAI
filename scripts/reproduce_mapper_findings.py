"""Reproduce and audit the provisional sand mapper on development evidence.

1. Buffer saturation: recompute provisional sand percentages for every Salwa
   2021Q1 composite and compare with the reported 116/153 at 100% and
   137/153 at >= 95%.
2. Development points: re-read the exact catalogued Sentinel-2 product for
   each of the 18 confirmed development points, check that the stored NDVI
   and red-SWIR2 values are reproduced (scale, offset and band alignment),
   apply the provisional rule, and record per-band reflectance and SCL.
3. Mask audit: SCL class shares inside every Salwa 2021 buffer window.

Only development evidence is used. No independent assessment label is read.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
from pyproj import Transformer

from mheel.imagery import provisional_sand_rule
from mheel.io import read_csv, sha256, write_csv, write_json
from mheel.reference_validation import exact_item, read_window, snapped_grid, spectral_features

OUT = Path("outputs/review/reference_validation/mapper_diagnostics")
DEV = Path("outputs/imports/drive_2026-12-13/MHEEL_Confirmed_Development_18_Points.csv")
QUARTER = {"ahsa_salwa-s0050": ("ahsa_salwa", "2021Q4"), "batha_haradh-s0154": ("batha_haradh", "2024Q3")}


def buffer_saturation(root: Path) -> dict:
    rows = []
    for tif in sorted(root.glob("outputs/satellite/cog_archive_review/ahsa_salwa-s*/2021Q1/*_2021Q1.tif")):
        with rasterio.open(tif) as src:
            red, nir, swir = src.read().astype("float64")
        valid = np.isfinite(red) & np.isfinite(nir) & np.isfinite(swir)
        sand = provisional_sand_rule(red, nir, swir, valid)
        ndvi = sand["ndvi"][valid]
        rows.append({"segment_id": tif.parent.parent.name, "valid_pixels": int(valid.sum()),
                     "sand_pixels": int(sand["sand"].sum()),
                     "sand_percent": 100.0 * sand["sand"].sum() / valid.sum(),
                     "fail_ndvi": int((valid & (sand["ndvi"] > 0.2)).sum()),
                     "fail_brightness": int((valid & (sand["brightness"] < 0.12)).sum()),
                     "fail_swir": int((valid & (swir < 0.08)).sum()),
                     "median_brightness": float(np.median(sand["brightness"][valid])),
                     "p05_brightness": float(np.percentile(sand["brightness"][valid], 5)),
                     "median_ndvi": float(np.median(ndvi)), "median_swir16": float(np.median(swir[valid]))})
    frame = pd.DataFrame(rows)
    write_csv(OUT / "salwa_2021Q1_buffer_sand.csv", frame.to_dict("records"), list(frame.columns))
    return {"segments": len(frame), "at_100": int((frame.sand_pixels == frame.valid_pixels).sum()),
            "at_or_above_95": int((frame.sand_percent >= 95).sum()),
            "median_percent": float(frame.sand_percent.median()),
            "min_percent": float(frame.sand_percent.min()),
            "pixels_failing": {k: int(frame[k].sum()) for k in ("fail_ndvi", "fail_brightness", "fail_swir")},
            "valid_pixels": int(frame.valid_pixels.sum()),
            "median_buffer_brightness_range": [float(frame.median_brightness.min()), float(frame.median_brightness.max())]}


def development_points(root: Path) -> dict:
    rows = read_csv(DEV)
    to_utm = Transformer.from_crs(4326, 32639, always_xy=True)
    session = requests.Session()
    scenes = {}
    out = []
    for row in rows:
        corridor, quarter = QUARTER[row["segment_id"]]
        inventory = json.loads((root / "outputs/satellite/archive_inventory" / corridor / f"{quarter}.json").read_text())
        day = row["sentinel_date"].replace("-", "")
        candidates = [s["scene_id"] for s in inventory["scenes"]
                      if s["scene_id"][11:19] == day and row["segment_id"] in s["segment_ids"]]
        x, y = to_utm.transform(float(row["longitude"]), float(row["latitude"]))
        grid = snapped_grid((x - 5, y - 5, x + 5, y + 5))
        for scene_id in candidates:
            key = (scene_id, row["sample_id"])
            if scene_id not in scenes:
                scenes[scene_id] = exact_item(scene_id, float(row["longitude"]), float(row["latitude"]), session)
            window = read_window(scenes[scene_id], grid)
            a = window["arrays"]
            if a["red"].shape != (1, 1) and a["red"].size != 1:
                # A point exactly on a cell edge yields two cells; keep the one containing it.
                col = int((x - grid["bounds"][0]) // 10)
                row_index = int((grid["bounds"][3] - y) // 10)
                a = {k: v[row_index:row_index + 1, col:col + 1] for k, v in a.items()}
            f = spectral_features(a)
            out.append({
                "sample_id": row["sample_id"], "segment_id": row["segment_id"], "reference_label": row["reference_label"],
                "scene_id": scene_id, "baseline": window["baseline"], "public_item": window["item_id"],
                "public_offset_applied": window["public_offset_applied"], "scl": int(a["scl"].ravel()[0]),
                "valid": bool(a["valid"].ravel()[0]),
                **{band: float(a[band].ravel()[0]) for band in ("blue", "green", "red", "nir", "swir16", "swir22")},
                **{name: float(np.asarray(v).ravel()[0]) for name, v in f.items()},
                "stored_ndvi": float(row["ndvi"]), "stored_red_swir2": float(row["red_swir2"]),
                "ndvi_diff": float(np.asarray(f["ndvi"]).ravel()[0]) - float(row["ndvi"]),
                "red_swir2_diff": float(np.asarray(f["red_swir2"]).ravel()[0]) - float(row["red_swir2"]),
            })
    frame = pd.DataFrame(out)
    write_csv(OUT / "development_point_features.csv", frame.to_dict("records"), list(frame.columns))
    matched = frame.loc[frame.ndvi_diff.abs().lt(1e-6) & frame.red_swir2_diff.abs().lt(1e-6)]
    summary = {"points": len(rows), "scene_point_reads": len(frame), "scenes": sorted(scenes),
               "points_reproduced_exactly": int(matched.sample_id.nunique()),
               "max_abs_ndvi_diff": float(frame.ndvi_diff.abs().min() if len(frame) else np.nan)}
    best = frame.loc[frame.groupby("sample_id").ndvi_diff.apply(lambda d: d.abs().idxmin())]
    summary["per_point_best_match_max_abs_diff"] = {
        "ndvi": float(best.ndvi_diff.abs().max()), "red_swir2": float(best.red_swir2_diff.abs().max())}
    summary["provisional_rule_on_best_match"] = {
        label: {"sand": int(g.provisional_sand.astype(bool).sum()), "total": len(g)}
        for label, g in best.groupby("reference_label")}
    write_csv(OUT / "development_point_features_matched.csv", best.to_dict("records"), list(best.columns))
    return summary


def scl_audit(root: Path) -> dict:
    counts: Counter = Counter()
    for npz in sorted(root.glob("data/interim/cog_archive/ahsa_salwa/2021Q*/*.npz")):
        with np.load(npz) as data:
            for key in data.files:
                if key.endswith("__scl"):
                    values, n = np.unique(data[key], return_counts=True)
                    counts.update(dict(zip(values.tolist(), n.tolist())))
    total = sum(v for k, v in counts.items() if k != 0)
    return {"windows_source": "data/interim/cog_archive/ahsa_salwa/2021Q*", "pixel_observations": total,
            "share_by_scl": {str(k): counts[k] / total for k in sorted(counts) if k != 0}}


def main():
    argparse.ArgumentParser().parse_args()
    root = Path.cwd()
    OUT.mkdir(parents=True, exist_ok=True)
    result = {"development_input": str(DEV), "development_input_sha256": sha256(DEV),
              "rule": "provisional_sand_rule defaults: ndvi<=0.2, brightness>=0.12, B11>=0.08",
              "salwa_2021Q1_buffers": buffer_saturation(root),
              "development_points": development_points(root),
              "scl_salwa_2021": scl_audit(root)}
    write_json(OUT / "reproduction.json", result)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
