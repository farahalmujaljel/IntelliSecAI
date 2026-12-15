"""Lay out prediction-blind candidate cells on a registered reference image.

Candidates are Sentinel-2 10 m cells on a fixed 60 m lattice inside the 200 m
buffer (every sixth row and column of the site grid), chosen before any
labelling and without mapper output. Each cell is drawn on the reference at
its registered position (yellow) inside its shift envelope (cyan): the fitted
displacement +/-10 m on each axis, widened to include every tile-wise shift.
A label is admissible only when one surface fills the whole envelope.
"""
import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import box

from mheel.io import write_csv, write_json

SITES = Path("outputs/review/reference_validation/sites")
STEP = 6
VIEW_M = 400


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("segment")
    args = parser.parse_args()
    site = SITES / args.segment
    sentinel = json.loads((site / "sentinel.json").read_text())
    registration = json.loads((site / "registration.json").read_text())
    reference = json.loads((site / "reference.json").read_text())
    left, bottom, right, top = sentinel["grid_bounds"]
    rows, cols = sentinel["grid_shape"]
    dx, dy = registration["dx_east_m"], registration["dy_north_m"]
    tdx = [t["dx_m"] for t in registration["tile_shifts"]]
    tdy = [t["dy_m"] for t in registration["tile_shifts"]]
    envelope = {"x": [min(dx - 10, *tdx), max(dx + 10, *tdx)], "y": [min(dy - 10, *tdy), max(dy + 10, *tdy)]}
    buffer = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id").geometry[args.segment]
    valid = np.load(site / "sentinel.npz")["valid"]
    to_wgs = Transformer.from_crs(32639, 4326, always_xy=True)
    cells = []
    for r in range(STEP // 2, rows, STEP):
        for c in range(STEP // 2, cols, STEP):
            x0, y1 = left + c * 10, top - r * 10
            if not buffer.contains(box(x0, y1 - 10, x0 + 10, y1)) or not valid[r, c]:
                continue
            lon, lat = to_wgs.transform(x0 + 5, y1 - 5)
            cells.append({"cell_id": f"{args.segment}-r{r:03d}c{c:03d}", "row": r, "col": c,
                          "x_centre": x0 + 5, "y_centre": y1 - 5, "longitude": lon, "latitude": lat})
    image = Image.open(site / reference["image"]).convert("RGB")
    rl, _, _, rt = reference["bbox"]
    px = reference["pixel_m"]
    draw = ImageDraw.Draw(image)
    to_px = lambda x, y: ((x - rl) / px, (rt - y) / px)
    for number, cell in enumerate(cells, 1):
        cell["number"] = number
        x0, y1 = cell["x_centre"] - 5, cell["y_centre"] + 5
        draw.rectangle([to_px(x0 + envelope["x"][0], y1 + envelope["y"][1]),
                        to_px(x0 + 10 + envelope["x"][1], y1 - 10 + envelope["y"][0])], outline=(0, 255, 255), width=1)
        draw.rectangle([to_px(x0 + dx, y1 + dy), to_px(x0 + 10 + dx, y1 - 10 + dy)], outline=(255, 255, 0), width=1)
        tx, ty = to_px(x0 + envelope["x"][1] + 10, y1 + envelope["y"][1])
        draw.text((tx + 2, ty), str(number), fill=(255, 0, 255))
    sheets = []
    x = left
    while x < right:
        crop = [int((x - rl) / px), 0, int(min(x + VIEW_M + 60, right + 60) - rl) // int(px), image.height]
        name = f"cells_{len(sheets) + 1}.png"
        image.crop(crop).save(site / name)
        sheets.append({"sheet": name, "x_range": [x, min(x + VIEW_M + 60, right + 60)],
                       "cells": [c["number"] for c in cells if x <= c["x_centre"] < x + VIEW_M]})
        x += VIEW_M
    image.save(site / "cells_all.png")
    write_csv(site / "candidate_cells.csv", cells, list(cells[0]))
    write_json(site / "candidate_cells.json", {"lattice_step_cells": STEP, "registration_shift_m": [dx, dy],
                                               "shift_envelope_m": envelope, "sheets": sheets, "candidates": len(cells),
                                               "selection": "fixed lattice inside the buffer, valid SCL; no mapper output"})
    print(len(cells), envelope, [s["sheet"] for s in sheets])


if __name__ == "__main__":
    main()
