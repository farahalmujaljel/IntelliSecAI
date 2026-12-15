"""Low-resolution reference previews of candidate buffers for site screening.

Screening only: previews choose sites for full-resolution review and never
carry cell labels. Mapper outputs are not opened.
"""
import argparse
from pathlib import Path

import geopandas as gpd
from PIL import Image, ImageDraw

from mheel.io import write_json
from mheel.reference_validation import export_reference

OUT = Path("outputs/review/reference_validation/site_screen/previews")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("segments", nargs="+")
    parser.add_argument("--pixel", type=float, default=2.5)
    parser.add_argument("--columns", type=int, default=4)
    args = parser.parse_args()
    buffers = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id")
    tiles, records = [], []
    for segment in args.segments:
        left, bottom, right, top = buffers.geometry[segment].buffer(100).bounds
        path = OUT / "tiles" / f"{segment}.png"
        record = export_reference((left, bottom, right, top), args.pixel, path)
        image = Image.open(path).convert("RGB")
        draw = ImageDraw.Draw(image)
        ring = buffers.geometry[segment].exterior.coords
        draw.line([((x - left) / args.pixel, (top - y) / args.pixel) for x, y in ring], fill=(255, 0, 255), width=2)
        draw.rectangle([0, 0, 150, 18], fill=(0, 0, 0))
        draw.text((3, 3), segment.replace("batha_haradh", "batha").replace("ahsa_salwa", "salwa"), fill=(255, 255, 0))
        tiles.append(image.resize((400, int(400 * image.height / image.width))))
        records.append({"segment_id": segment, **record})
    height = max(t.height for t in tiles)
    rows = (len(tiles) + args.columns - 1) // args.columns
    sheet = Image.new("RGB", (400 * args.columns, height * rows), (40, 40, 40))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, ((index % args.columns) * 400, (index // args.columns) * height))
    sheet.save(OUT / f"{args.name}.png")
    write_json(OUT / f"{args.name}.json", {"purpose": "site screening only; no labels", "tiles": records})


if __name__ == "__main__":
    main()
