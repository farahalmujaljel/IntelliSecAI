from pathlib import Path
import json

import numpy as np
import rasterio
from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/presentation/sand_mapping"
Q = ROOT / "outputs/satellite/bounded_archive_review/ahsa_salwa-s0001/2021Q1"
R = ROOT / "outputs/review/salwa_s0001_2021Q1_preliminary"
OUT.mkdir(parents=True, exist_ok=True)

SAND = (216, 176, 122)
NON_SAND = (78, 124, 116)
UNKNOWN = (196, 196, 196)
WHITE = (255, 255, 255)
SCALE = 8


def save(img, name, dpi=300):
    if img.mode != "RGB":
        bg = Image.new("RGB", img.size, WHITE)
        if "A" in img.getbands():
            bg.paste(img.convert("RGB"), mask=img.getchannel("A"))
        else:
            bg.paste(img.convert("RGB"))
        img = bg
    img.save(OUT / name, "PNG", dpi=(dpi, dpi), optimize=True)


def labeled_canvas(title, image, subtitle=None):
    pad = 42
    footer = 28 if subtitle else 0
    canvas = Image.new("RGB", (image.width + 2 * pad, image.height + pad + footer), WHITE)
    canvas.paste(image.convert("RGB"), (pad, pad))
    d = ImageDraw.Draw(canvas)
    d.text((pad, 10), title, fill=(25, 25, 25))
    if subtitle:
        d.text((pad, image.height + pad + 8), subtitle, fill=(80, 80, 80))
    return canvas


with rasterio.open(R / "classified.tif") as ds:
    classes = ds.read(1)
    raster_meta = {
        "width": ds.width,
        "height": ds.height,
        "count": ds.count,
        "dtype": ds.dtypes[0],
        "nodata": ds.nodata,
        "crs": str(ds.crs),
        "transform": list(ds.transform),
        "bounds": [ds.bounds.left, ds.bounds.bottom, ds.bounds.right, ds.bounds.top],
        "resolution": list(ds.res),
        "color_interpretation": [x.name for x in ds.colorinterp],
    }

false_color = Image.open(Q / "ahsa_salwa-s0001_2021Q1_false_color.png").convert("RGB")
provisional = Image.open(Q / "ahsa_salwa-s0001_2021Q1_provisional.png").convert("RGB")
if false_color.size != (raster_meta["width"], raster_meta["height"]):
    raise ValueError("False-color extent does not match classified raster dimensions")
if provisional.size != false_color.size:
    raise ValueError("Provisional preview extent does not match false-color dimensions")

false_color = false_color.resize((false_color.width * SCALE, false_color.height * SCALE), Image.Resampling.BILINEAR)
provisional = provisional.resize((provisional.width * SCALE, provisional.height * SCALE), Image.Resampling.BILINEAR)

save(labeled_canvas("Sentinel-2 false-color composite", false_color), "01_false_color_satellite.png")

def class_image(selected):
    out = np.full((*classes.shape, 3), WHITE, dtype=np.uint8)
    out[classes == selected] = SAND if selected == 2 else NON_SAND
    return Image.fromarray(out, "RGB").resize((classes.shape[1] * SCALE, classes.shape[0] * SCALE), Image.Resampling.NEAREST)


save(labeled_canvas("Provisional Sand Classification — Sand only", class_image(2)), "02_sand_only.png")
save(labeled_canvas("Provisional Sand Classification — Non-sand only", class_image(1)), "03_non_sand_only.png")

combined = np.full((*classes.shape, 3), WHITE, dtype=np.uint8)
combined[classes == 2] = SAND
combined[classes == 1] = NON_SAND
combined_image = Image.fromarray(combined, "RGB").resize((classes.shape[1] * SCALE, classes.shape[0] * SCALE), Image.Resampling.NEAREST)
save(labeled_canvas("Provisional Sand Classification", combined_image), "04_combined_classification.png")

# Nearest-neighbour enlargement preserves each actual classified pixel.
zoom = combined_image.copy()
zd = ImageDraw.Draw(zoom)
for x in range(0, zoom.width + 1, SCALE):
    zd.line((x, 0, x, zoom.height), fill=(245, 245, 245), width=1)
for y in range(0, zoom.height + 1, SCALE):
    zd.line((0, y, zoom.width, y), fill=(245, 245, 245), width=1)
save(labeled_canvas("Provisional Sand Classification — pixel-level zoom", zoom, "8× nearest-neighbour enlargement; grid cells are source pixels"), "05_classification_pixel_zoom.png")

comparison = Image.new("RGB", (false_color.width * 2 + 3 * 18, false_color.height + 2 * 42), WHITE)
comparison.paste(false_color, (18, 42))
comparison.paste(provisional, (false_color.width + 36, 42))
cd = ImageDraw.Draw(comparison)
cd.text((18, 10), "Sentinel-2 false-color", fill=(25, 25, 25))
cd.text((false_color.width + 36, 10), "Provisional classification", fill=(25, 25, 25))
cd.text((18, false_color.height + 50), "Same raster dimensions: 77×98 pixels", fill=(80, 80, 80))
save(comparison, "06_satellite_provisional_comparison.png")

counts = {int(v): int((classes == v).sum()) for v in np.unique(classes)}
provenance_path = OUT / "provenance.json"
existing = json.loads(provenance_path.read_text()) if provenance_path.exists() else {}
existing.update({
    "export_status": "completed_feasible_exports",
    "reason": "Feasible presentation exports were generated from the supplied existing artifacts. Complete or approved results from other corridors were not required.",
    "corridor": "Al-Ahsa-Salwa",
    "segment_id": "ahsa_salwa-s0001",
    "observation_quarter": "2021Q1",
    "classification_status": "provisional_sand_classification; not approved",
    "source_artifacts": [
        str(Q / "ahsa_salwa-s0001_2021Q1_false_color.png"),
        str(Q / "ahsa_salwa-s0001_2021Q1_provisional.png"),
        str(R / "classified.tif"),
        str(R / "counts.csv"),
    ],
    "raster_encoding": {"1": "non-sand", "2": "sand", "255": "NoData/outside buffer"},
    "unknown_class": {"available": False, "reason": "NoData is explicitly outside-buffer, not unknown; no unknown code is present."},
    "raster_metadata": raster_meta,
    "pixel_counts_from_raster": {
        "total_raster_pixels": int(classes.size),
        "sand_pixels": counts.get(2, 0),
        "non_sand_pixels": counts.get(1, 0),
        "unknown_pixels": None,
        "valid_pixels": counts.get(1, 0) + counts.get(2, 0),
        "nodata_outside_buffer_pixels": counts.get(255, 0),
        "sand_coverage_percentage": 100.0 * counts.get(2, 0) / (counts.get(1, 0) + counts.get(2, 0)),
    },
    "verified_provisional_counts": {"sand_pixels": 3880, "non_sand_pixels": 94, "valid_pixels": 3974, "unknown_pixels": None, "sand_coverage_percentage": 97.6346},
    "generated_files": [
        "01_false_color_satellite.png",
        "02_sand_only.png",
        "03_non_sand_only.png",
        "04_combined_classification.png",
        "05_classification_pixel_zoom.png",
        "06_satellite_provisional_comparison.png",
    ],
    "images_exported": [
        "01_false_color_satellite.png",
        "02_sand_only.png",
        "03_non_sand_only.png",
        "04_combined_classification.png",
        "05_classification_pixel_zoom.png",
        "06_satellite_provisional_comparison.png",
    ],
    "pixel_grid_exported": True,
    "export_spec": {"format": "PNG", "dpi": 300, "background": "white", "display_scale_factor": SCALE, "nearest_neighbor_pixel_preservation": True},
    "limitations": ["Classification is provisional and not approved.", "Unknown pixels are unavailable; NoData pixels are outside the analysis buffer and were rendered white.", "The false-color source is preserved as provided; no true-color RGB image was fabricated."],
    "pipeline_modified": False,
    "active_workers_interrupted": False,
})
provenance_path.write_text(json.dumps(existing, indent=2) + "\n")
