"""Register the fixed s0030 reference image and prepare ten blind cell views."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
import requests
from pyproj import Transformer
from shapely.geometry import Polygon
from shapely.ops import unary_union
from rasterio.features import rasterize
from rasterio.transform import Affine, from_bounds, rowcol, xy
from rasterio.warp import Resampling, reproject

from mheel.io import sha256, write_csv, write_json


SITE = "ahsa_salwa-s0030"
SCENE = "S2B_MSIL2A_20240829T071619_N0511_R006_T39RUH_20240829T105244"
OUT = Path("outputs/review/salwa_s0030_independent_candidate")
SAT = Path("outputs/satellite/bounded_archive_review") / SITE / "2024Q3"
SERVICE = "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet", type=Path, default=OUT)
    args = parser.parse_args()
    out = args.packet
    provenance = json.loads((out / "provenance.json").read_text())
    site = provenance["site"]
    scene = provenance["sentinel_scene"]["scene_id"]
    acquired = provenance["sentinel_scene"]["acquisition_utc"]
    quarter = f"{acquired[:4]}Q{(int(acquired[5:7]) - 1) // 3 + 1}"
    checkpoint_path = SAT.parents[1] / site / quarter / "crops" / f"{scene}.json"
    crop_path = checkpoint_path.with_suffix(".npz")
    checkpoint = json.loads(checkpoint_path.read_text())
    if sha256(crop_path) != checkpoint["crop_sha256"]:
        raise ValueError("crop checkpoint checksum mismatch")
    settings = checkpoint["settings"]
    transform = Affine(*settings["transform"][:6])
    height, width = settings["shape"]
    with np.load(crop_path) as data:
        bands = data["bands"]
        valid = data["valid"].astype(bool)

    buffers = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id")
    buffer = buffers.loc[site].geometry
    geographic = gpd.GeoSeries([buffer], crs=buffers.crs).to_crs(4326).iloc[0]
    minx, miny, maxx, maxy = geographic.bounds
    export_path = out / "reference_export_metadata.json"
    if export_path.is_file():
        export = json.loads(export_path.read_text())
    else:
        response = requests.get(SERVICE, params={
            "f": "json", "bbox": f"{minx},{miny},{maxx},{maxy}", "bboxSR": 4326,
            "imageSR": 4326, "size": "1600,900", "format": "jpg", "transparent": "false",
        }, timeout=30)
        response.raise_for_status()
        export = response.json()
        write_json(out / "reference_export_metadata.json", export)
    reference = np.asarray(Image.open(out / "reference_imagery.jpg").convert("RGB"))
    extent = export["extent"]
    bounds = (extent["xmin"], extent["ymin"], extent["xmax"], extent["ymax"])
    source_transform = from_bounds(*bounds, reference.shape[1], reference.shape[0])

    reference_grid = np.zeros((3, height, width), dtype=np.float32)
    for band_index in range(3):
        reproject(reference[:, :, band_index].astype(np.float32), reference_grid[band_index],
                  src_transform=source_transform, src_crs="EPSG:4326",
                  dst_transform=transform, dst_crs=settings["crs"],
                  resampling=Resampling.bilinear)

    # Fixed road-centre landmarks, chosen before point labeling. The centerline
    # only bounds the search; the minimum in each image supplies the landmark.
    line = gpd.read_file("data/processed/geometry.gpkg", layer="segments_1km").set_index("segment_id").loc[site].geometry
    guide = rasterize([(line, 1)], out_shape=(height, width), transform=transform)
    columns = np.flatnonzero(guide.any(axis=0))
    gray = reference_grid.mean(axis=0)
    red = bands[0]
    landmarks = []
    for index, column in enumerate(np.linspace(columns[1], columns[-2], 7, dtype=int), 1):
        guide_rows = np.where(guide[:, max(0, column - 1):min(width, column + 2)].any(axis=1))[0]
        expected = int(np.median(guide_rows))
        window = np.arange(max(0, expected - 5), min(height, expected + 6))
        ref_profile = np.nanmean(gray[:, max(0, column - 1):min(width, column + 2)], axis=1)
        sat_profile = np.nanmean(red[:, max(0, column - 1):min(width, column + 2)], axis=1)
        ref_row = int(window[np.nanargmin(ref_profile[window])])
        sat_row = int(window[np.nanargmin(sat_profile[window])])
        ref_x, ref_y = xy(transform, ref_row, column)
        sat_x, sat_y = xy(transform, sat_row, column)
        landmarks.append({
            "landmark_id": f"road-centre-{index}", "column": column,
            "reference_row": ref_row, "sentinel_row": sat_row,
            "reference_easting_m": ref_x, "reference_northing_m": ref_y,
            "sentinel_easting_m": sat_x, "sentinel_northing_m": sat_y,
            "residual_east_m": sat_x - ref_x, "residual_north_m": sat_y - ref_y,
            "residual_m": float(np.hypot(sat_x - ref_x, sat_y - ref_y)),
            "feature": "permanent divided-road center",
        })
    write_csv(out / "alignment_landmarks.csv", landmarks, list(landmarks[0]))
    residuals = np.array([row["residual_m"] for row in landmarks])

    labels = list(csv.DictReader((out / "blind_labels.csv").open()))
    to_utm = Transformer.from_crs(4326, settings["crs"], always_xy=True)
    to_deg = Transformer.from_crs(settings["crs"], 4326, always_xy=True)
    reference_date = provenance["reference_point_date"]
    footprints = []
    for feature in provenance["footprint_metadata"].get("features", []):
        if str(feature["attributes"].get("SRC_DATE")) != reference_date.replace("-", ""):
            continue
        polygon = Polygon()
        for ring in feature["geometry"]["rings"]:
            polygon = polygon.symmetric_difference(Polygon(ring).buffer(0))
        footprints.append(polygon)
    footprint = unary_union(footprints)
    reviewed = []
    for item in labels:
        east, north = to_utm.transform(float(item["longitude"]), float(item["latitude"]))
        r, c = rowcol(transform, east, north)
        left, top = transform * (c, r)
        right, bottom = transform * (c + 1, r + 1)
        corners = [to_deg.transform(left, top), to_deg.transform(right, top),
                   to_deg.transform(right, bottom), to_deg.transform(left, bottom)]
        item.update({
            "sentinel_pixel_row": r, "sentinel_pixel_col": c,
            "cell_west": min(x for x, _ in corners), "cell_south": min(y for _, y in corners),
            "cell_east": max(x for x, _ in corners), "cell_north": max(y for _, y in corners),
            "footprint_coverage": "covered_by_dated_polygon" if footprint.covers(Polygon(corners)) else "unverified",
            "alignment_rmse_m": float(np.sqrt(np.mean(residuals**2))),
            "alignment_max_residual_m": float(residuals.max()),
            "alignment_sensitive": "pending_visual_review",
        })
        reviewed.append(item)

    # High-resolution blind cell overlay.
    fig, ax = plt.subplots(figsize=(16, 9), dpi=150)
    ax.imshow(reference)
    for number, item in enumerate(reviewed, 1):
        x0 = (float(item["cell_west"]) - bounds[0]) / (bounds[2] - bounds[0]) * reference.shape[1]
        x1 = (float(item["cell_east"]) - bounds[0]) / (bounds[2] - bounds[0]) * reference.shape[1]
        y0 = (bounds[3] - float(item["cell_north"])) / (bounds[3] - bounds[1]) * reference.shape[0]
        y1 = (bounds[3] - float(item["cell_south"])) / (bounds[3] - bounds[1]) * reference.shape[0]
        ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, edgecolor="red", linewidth=2))
        ax.text((x0 + x1) / 2, (y0 + y1) / 2, str(number), color="white", ha="center", va="center",
                bbox={"facecolor": "red", "alpha": .75, "pad": 2, "edgecolor": "none"})
    ax.set_axis_off()
    ax.set_title("Blind reference cells")
    fig.tight_layout()
    fig.savefig(out / "blind_cells_overlay.png", bbox_inches="tight")
    plt.close(fig)

    # Enlarged, prediction-blind cell panels for the actual human review.
    fig, axes = plt.subplots(2, 5, figsize=(15, 6), dpi=180)
    for number, (ax, item) in enumerate(zip(axes.flat, reviewed), 1):
        x0 = (float(item["cell_west"]) - bounds[0]) / (bounds[2] - bounds[0]) * reference.shape[1]
        x1 = (float(item["cell_east"]) - bounds[0]) / (bounds[2] - bounds[0]) * reference.shape[1]
        y0 = (bounds[3] - float(item["cell_north"])) / (bounds[3] - bounds[1]) * reference.shape[0]
        y1 = (bounds[3] - float(item["cell_south"])) / (bounds[3] - bounds[1]) * reference.shape[0]
        pad = 45
        xa, xb = max(0, int(x0) - pad), min(reference.shape[1], int(x1) + pad)
        ya, yb = max(0, int(y0) - pad), min(reference.shape[0], int(y1) + pad)
        ax.imshow(reference[ya:yb, xa:xb])
        ax.add_patch(plt.Rectangle((x0 - xa, y0 - ya), x1 - x0, y1 - y0,
                                   fill=False, edgecolor="red", linewidth=2))
        ax.set_title(f"{number}: {item['sample_id'].split('-')[-1]}")
        ax.set_axis_off()
    fig.suptitle("Full 10 m cells (red) with 20–30 m context | labels hidden")
    fig.tight_layout()
    fig.savefig(out / "blind_cell_contact_sheet.png", bbox_inches="tight")
    plt.close(fig)

    def stretch(array: np.ndarray, mask: np.ndarray) -> np.ndarray:
        values = np.moveaxis(array, 0, -1)
        lo = np.nanpercentile(values[mask], 2, axis=0)
        hi = np.nanpercentile(values[mask], 98, axis=0)
        return np.clip((values - lo) / np.maximum(hi - lo, 1e-6), 0, 1)

    ref_rgb = np.moveaxis(reference_grid, 0, -1) / 255.0
    sat_rgb = stretch(np.stack([bands[0], bands[1], bands[2]]), valid)
    fig, axes = plt.subplots(1, 3, figsize=(16, 5), dpi=150)
    axes[0].imshow(ref_rgb); axes[0].set_title("Reference reprojected to 10 m grid")
    axes[1].imshow(sat_rgb); axes[1].set_title("Sentinel-2 B04/B08/B11")
    axes[2].imshow(ref_rgb); axes[2].imshow(sat_rgb, alpha=.45); axes[2].set_title("Georeferenced overlay")
    for ax in axes:
        for row in landmarks:
            ax.plot(row["column"], row["reference_row"], "+", color="red", markersize=7)
        ax.set_axis_off()
    fig.suptitle(f"Stable-road registration: RMSE {np.sqrt(np.mean(residuals**2)):.1f} m; max {residuals.max():.1f} m")
    fig.tight_layout()
    fig.savefig(out / "alignment_overlay.png", bbox_inches="tight")
    plt.close(fig)

    write_csv(out / "registered_cells.csv", reviewed, list(reviewed[0]))
    write_json(out / "alignment_summary.json", {
        "reference": f"Esri World Imagery {reference_date}",
        "sentinel_scene": scene, "sentinel_crop_sha256": sha256(crop_path),
        "reference_image_sha256": sha256(out / "reference_imagery.jpg"),
        "method": "seven divided-road centre matches on the common 10 m grid; centerline used only as a local search guide",
        "landmark_count": len(landmarks), "rmse_m": float(np.sqrt(np.mean(residuals**2))),
        "maximum_residual_m": float(residuals.max()),
        "registration_limit": "Same-column road cross-sections measure cross-road agreement only. Along-road displacement needs a distinct junction or structure. Residuals are quantized at 10 m.",
        "sentinel_grid_transform": list(transform), "reference_export_transform": list(source_transform),
        "labels_finalized": False, "classifier_outputs_viewed_before_labeling": False,
    })
    print(f"alignment RMSE={np.sqrt(np.mean(residuals**2)):.2f} m max={residuals.max():.2f} m")


if __name__ == "__main__":
    main()
