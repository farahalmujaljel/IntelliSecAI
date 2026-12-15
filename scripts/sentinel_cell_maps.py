"""Licence-safe site maps: candidate cells and technical labels on the Sentinel-2 scene.

    .venv/bin/python scripts/sentinel_cell_maps.py

For each registered site, writes sites/<segment>/s2_cells.png: the exact
Sentinel-2 L2A cell values in true colour (Copernicus data, free to
redistribute with attribution), the 200 m buffer outline, every candidate cell
numbered as in candidate_cells.csv, and the frozen technical label as the box
colour (sand, non-sand, uncertain). No basemap imagery is used, so the maps can
travel with the transfer package in place of the Esri-based overlays.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SITES = ROOT / "outputs/review/reference_validation/sites"
SCALE = 6  # output pixels per 10 m cell
COLOURS = {"sand": (0, 229, 255), "non_sand": (255, 0, 255), "uncertain": (210, 210, 210)}


def main() -> int:
    buffers = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id").geometry
    for site in sorted(p for p in SITES.iterdir() if p.is_dir()):
        meta = json.loads((site / "sentinel.json").read_text())
        left, bottom, right, top = meta["grid_bounds"]
        with np.load(site / "sentinel.npz") as data:
            rgb_bands = [data[b] for b in ("red", "green", "blue")]
            valid = data["valid"]
        rgb = np.zeros(valid.shape + (3,), dtype="uint8")
        lo, hi = np.nanpercentile(np.stack([b[valid] for b in rgb_bands]), [1, 99])
        for i, band in enumerate(rgb_bands):
            rgb[..., i] = np.clip((band - lo) / (hi - lo) * 255, 0, 255).astype("uint8")
        image = Image.fromarray(rgb).resize((valid.shape[1] * SCALE, valid.shape[0] * SCALE), Image.Resampling.NEAREST)
        draw = ImageDraw.Draw(image)
        to_px = lambda x, y: ((x - left) / 10 * SCALE, (top - y) / 10 * SCALE)
        outline = buffers[site.name].exterior.coords
        draw.line([to_px(x, y) for x, y in outline], fill=(255, 255, 255), width=2)
        labels = pd.read_csv(site / "blind_labels.csv").set_index("cell_id")
        cells = pd.read_csv(site / "candidate_cells.csv")
        for cell in cells.itertuples():
            label = labels.at[cell.cell_id, "binary_label"]
            x0, y1 = cell.x_centre - 5, cell.y_centre + 5
            draw.rectangle([to_px(x0, y1), to_px(x0 + 10, y1 - 10)], outline=COLOURS[label], width=2)
            draw.text(to_px(x0 + 11, y1 + 1), str(cell.number), fill=(255, 255, 255))
        legend = Image.new("RGB", (image.width, 26), (255, 255, 255))
        ld = ImageDraw.Draw(legend)
        x = 6
        for name, colour in COLOURS.items():
            ld.rectangle([x, 7, x + 12, 19], outline=colour, width=3)
            ld.text((x + 18, 7), name.replace("_", "-"), fill=(25, 25, 25))
            x += 110
        ld.text((x, 7), f"{site.name}  Sentinel-2 {meta['scene_id'][11:19]} (Copernicus)  technical labels, not human-approved",
                fill=(102, 102, 102))
        out = Image.new("RGB", (image.width, image.height + legend.height), (255, 255, 255))
        out.paste(image, (0, 0))
        out.paste(legend, (0, image.height))
        out.save(site / "s2_cells.png")
        print(site.name, len(cells))
    return 0


if __name__ == "__main__":
    sys.exit(main())
