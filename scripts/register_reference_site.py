"""Acquire and register one reference site against its exact Sentinel-2 scene.

Saves, under outputs/review/reference_validation/sites/<segment>/:
- reference.png/.json   dated basemap at 1 m (zoom-17 tiles) in EPSG:32639, with checksum
- footprint.json        dated source footprints covering the box and their map levels
- sentinel.npz/.json    exact catalogued L2A product on the 10 m grid (reflectance, SCL)
- registration.json     displacement maximising normalised cross-correlation between
                        Sentinel visible brightness and the reference aggregated to 10 m,
                        searched over +/-30 m in 1 m steps; per-axis tolerance; tile shifts
- registration.png      Sentinel true colour beside the registered, aggregated reference

No mapper output is read. The displacement d means the ground under Sentinel
cell footprint F appears in the reference at F + d.
"""
import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
from PIL import Image
from pyproj import Transformer
from shapely.geometry import Polygon, box

from mheel.io import sha256, write_json
from mheel.reference_validation import exact_item, export_reference, read_window, reference_footprints, snapped_grid

OUT = Path("outputs/review/reference_validation/sites")
SCREEN = Path("outputs/review/reference_validation/site_screen/dated_coverage.csv")
PIXEL = 1.0
SEARCH = 30
LEVELS = (17, 17)


def aggregate(fine: np.ndarray, dx: int, dy: int, shape: tuple[int, int]) -> np.ndarray:
    """Mean of 10x10 one-metre pixels for each 10 m cell shifted by (dx east, dy north) metres."""
    rows, cols = shape
    r0, c0 = SEARCH - dy, SEARCH + dx
    window = fine[r0:r0 + rows * 10, c0:c0 + cols * 10]
    return window.reshape(rows, 10, cols, 10).mean(axis=(1, 3))


def ncc(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum()))


def best_shift(fine, target, mask):
    scores = np.full((2 * SEARCH + 1, 2 * SEARCH + 1), np.nan)
    for i, dy in enumerate(range(-SEARCH, SEARCH + 1)):
        for j, dx in enumerate(range(-SEARCH, SEARCH + 1)):
            scores[i, j] = ncc(aggregate(fine, dx, dy, target.shape)[mask], target[mask])
    i, j = np.unravel_index(np.nanargmax(scores), scores.shape)
    return int(j - SEARCH), int(i - SEARCH), scores


def tolerance(scores, axis, peak, drop=0.01):
    profile = scores[peak[0], :] if axis == "x" else scores[:, peak[1]]
    good = np.flatnonzero(profile >= profile.max() - drop) - SEARCH
    return [int(good.min()), int(good.max())]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("segment")
    parser.add_argument("--scene", help="catalogued scene to use instead of the screen's nearest (recorded)")
    args = parser.parse_args()
    import pandas as pd
    screen = pd.read_csv(SCREEN).set_index("segment_id").loc[args.segment]
    out = OUT / args.segment
    out.mkdir(parents=True, exist_ok=True)
    buffers = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id")
    grid = snapped_grid(buffers.geometry[args.segment].buffer(150).bounds)
    left, bottom, right, top = grid["bounds"]
    # Reference covers the grid plus the search margin so every shift stays inside it.
    ref_bounds = (left - SEARCH, bottom - SEARCH, right + SEARCH, top + SEARCH)
    to_wgs = Transformer.from_crs(32639, 4326, always_xy=True)
    corners = [to_wgs.transform(x, y) for x, y in box(*ref_bounds).exterior.coords]
    box_wgs = Polygon(corners)
    features = reference_footprints(box_wgs.bounds)
    covering = []
    for f in features:
        rings = f["geometry"]["rings"]
        if Polygon(rings[0], rings[1:]).contains(box_wgs):
            a = f["attributes"]
            covering.append({**a, "serves_export_levels": a["MinMapLevel"] <= LEVELS[0] and a["MaxMapLevel"] >= LEVELS[1]})
    dated = [c for c in covering if str(c["SRC_DATE"]) == screen.reference_date.replace("-", "")]
    write_json(out / "footprint.json", {"box_wgs84": list(box_wgs.bounds), "covering_footprints": covering,
                                         "screen_reference_date": screen.reference_date,
                                         "dated_footprint_covers_box": bool(dated),
                                         "dated_footprint_serves_export_levels": bool(dated) and all(
                                             c["serves_export_levels"] for c in dated),
                                         "other_footprints_at_export_levels": [
                                             c["SRC_DATE"] for c in covering if c["serves_export_levels"] and c not in dated]})
    reference = export_reference(ref_bounds, PIXEL, out / "reference.png")
    rgb = np.asarray(Image.open(out / "reference.png").convert("RGB"), dtype="float64")
    gray = rgb.mean(axis=2)
    fine = gray  # 1 m pixels
    lon, lat = to_wgs.transform((left + right) / 2, (bottom + top) / 2)
    scene_id = args.scene or screen.sentinel_scene_id
    item = exact_item(scene_id, lon, lat, accept_other_processing=True)
    window = read_window(item, grid)
    a = window["arrays"]
    np.savez_compressed(out / "sentinel.npz", **{k: v for k, v in a.items()})
    write_json(out / "sentinel.json", {k: v for k, v in window.items() if k != "arrays"} | {
        "scene_id": scene_id, "screen_nearest_scene_id": screen.sentinel_scene_id,
        "scene_override_reason": "nearest catalogued scene has no public copy" if args.scene else None, "grid_bounds": list(grid["bounds"]), "grid_shape": list(grid["shape"]),
        "crs": "EPSG:32639", "npz_sha256": sha256(out / "sentinel.npz")})
    visible = (a["blue"] + a["green"] + a["red"]) / 3
    mask = a["valid"] & np.isfinite(visible)
    dx, dy, scores = best_shift(fine, visible, mask)
    peak = (dy + SEARCH, dx + SEARCH)
    rows, cols = grid["shape"]
    tiles = []
    for name, rs, cs in (("west", slice(None), slice(0, cols // 2)), ("east", slice(None), slice(cols // 2, None)),
                         ("north", slice(0, rows // 2), slice(None)), ("south", slice(rows // 2, None), slice(None))):
        tile_mask = np.zeros_like(mask)
        tile_mask[rs, cs] = mask[rs, cs]
        tx, ty, tile_scores = best_shift(fine, visible, tile_mask)
        tiles.append({"tile": name, "dx_m": tx, "dy_m": ty, "ncc": float(np.nanmax(tile_scores))})
    residuals = [np.hypot(t["dx_m"] - dx, t["dy_m"] - dy) for t in tiles]
    result = {"method": "normalised cross-correlation of Sentinel visible mean (B02,B03,B04) with the reference "
                        "luminance aggregated to 10 m; +/-30 m search, 1 m steps",
              "dx_east_m": dx, "dy_north_m": dy, "ncc": float(np.nanmax(scores)),
              "ncc_at_zero_shift": float(scores[SEARCH, SEARCH]),
              "tolerance_0.01_x_m": tolerance(scores, "x", peak), "tolerance_0.01_y_m": tolerance(scores, "y", peak),
              "tile_shifts": tiles, "tile_residual_rmse_m": float(np.sqrt(np.mean(np.square(residuals)))),
              "tile_residual_max_m": float(np.max(residuals)), "valid_cells": int(mask.sum()),
              "reference_sha256": reference["sha256"]}
    write_json(out / "registration.json", result)
    registered = aggregate(fine, dx, dy, (rows, cols))
    true_colour = np.dstack([a["red"], a["green"], a["blue"]])
    true_colour = np.clip(true_colour / np.nanpercentile(true_colour, 99.5), 0, 1)
    left_img = Image.fromarray((np.nan_to_num(true_colour) * 255).astype("uint8")).resize((cols * 4, rows * 4), Image.NEAREST)
    norm = (registered - registered.min()) / np.ptp(registered)
    right_img = Image.fromarray((norm * 255).astype("uint8")).convert("RGB").resize((cols * 4, rows * 4), Image.NEAREST)
    panel = Image.new("RGB", (cols * 8 + 10, rows * 4), (255, 255, 255))
    panel.paste(left_img, (0, 0))
    panel.paste(right_img, (cols * 4 + 10, 0))
    panel.save(out / "registration.png")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
