"""Quantify manual tie points on the saved s0020 georeferenced overlay."""
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as PlotPolygon
import numpy as np
from affine import Affine
from PIL import Image
from pyproj import Transformer
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from mheel.io import read_csv, sha256, write_csv, write_json

PACKET = Path("outputs/review/sand_mapping_cross_corridor_followup/fresh_assessment/ahsa_salwa-s0020")
# Pixel picks on the reference and Sentinel panels of the saved PNG.
# The greenhouse enclosure supplies two corners from one structure.
PICKS = [
    ("southwest access crossing southern carriageway", (132, 424), (928, 424)),
    ("southwest paved access bend", (138, 534), (930, 533)),
    ("greenhouse southwest corner", (652, 303), (1444, 303)),
    ("greenhouse southeast corner", (744, 303), (1534, 304)),
]
SHIFT_INTERPRETATION = {
    "B01P01": "Road, verge and shrub mix changes with shifts",
    "B01P02": "Mottled bare ground remains substrate-ambiguous",
    "B02P01": "Bright bare ground remains ambiguous with varying track influence",
    "B02P02": "Shifts cross disturbed bright and dark patches",
    "B03P01": "Shifts cross the track and contrasting blue-gray surface",
    "B03P02": "Texture and sparse dark patches vary; substrate remains ambiguous",
    "B04P01": "Shifted cells move between pale track and adjacent bare ground",
    "B04P02": "Shifted cells cross diffuse bright-bare-ground boundary",
    "B05P01": "Muted bare ground remains substrate-ambiguous",
    "B05P02": "All nine viewed positions show greenhouse or dense boundary vegetation; non-sand candidate",
}


def main(packet=PACKET, picks=PICKS, panels=((15, 808), 223, 770, 351),
         check=None, interpretation=SHIFT_INTERPRETATION, stable_cell="B05P02"):
    left_edges, top_edge, panel_width, panel_height = panels
    overlay = packet / "alignment_overlay.png"
    summary = json.loads((packet / "alignment_summary.json").read_text())
    provenance = json.loads((packet / "provenance.json").read_text())
    crop = next((Path("outputs/satellite/bounded_archive_review") / provenance["site"] /
                 ("2025Q3" if provenance["site"] == "ahsa_salwa-s0010" else "2024Q3") / "crops").glob("*.json"))
    height, width = json.loads(crop.read_text())["settings"]["shape"]
    grid = Affine(*summary["sentinel_grid_transform"][:6])
    rows = []
    for name, ref, sat in picks + ([check] if check else []):
        coordinates = [grid * ((x - left) * width / panel_width, (y - top_edge) * height / panel_height)
                       for (x, y), left in zip((ref, sat), left_edges, strict=True)]
        (rx, ry), (sx, sy) = coordinates
        rows.append(dict(landmark=name, reference_x_px=ref[0], reference_y_px=ref[1],
                         sentinel_x_px=sat[0], sentinel_y_px=sat[1],
                         reference_easting_m=rx, reference_northing_m=ry,
                         sentinel_easting_m=sx, sentinel_northing_m=sy,
                         delta_east_m=sx-rx, delta_north_m=sy-ry))
    offsets = np.array([(r["delta_east_m"], r["delta_north_m"]) for r in rows])
    fit_offsets = offsets[:len(picks)]
    translation = fit_offsets.mean(axis=0)
    for row, residual in zip(rows, np.linalg.norm(offsets-translation, axis=1), strict=True):
        row["residual_m"] = float(residual)
        row["role"] = "check" if check and row["landmark"] == check[0] else "fit"
    write_csv(packet / "two_dimensional_landmarks.csv", rows, list(rows[0]))
    write_json(packet / "two_dimensional_fit.json", {
        "source_overlay_sha256": sha256(overlay),
        "reference_to_sentinel_utm_translation_m": translation.tolist(),
        "fit_rmse_m": float(np.sqrt(np.mean(np.sum((fit_offsets-translation)**2, axis=1)))),
        "independent_check_landmarks": int(check is not None),
        "check_residual_m": rows[-1]["residual_m"] if check else None,
        "limitation": "Approximate picks from two feature groups on 10 m panels. Fit residual is not independent accuracy.",
    })
    fig, ax = plt.subplots(figsize=(16, 5))
    ax.imshow(Image.open(overlay))
    for number, (_, ref, sat) in enumerate(picks + ([check] if check else []), 1):
        for point in (ref, sat):
            ax.scatter(*point, facecolors="none", edgecolors="cyan", s=65)
            ax.annotate(str(number), point, color="cyan", xytext=(6, 6), textcoords="offset points")
    ax.axis("off")
    fig.savefig(packet / "two_dimensional_tie_points.png", bbox_inches="tight")
    plt.close(fig)

    to_wgs = Transformer.from_crs(32639, 4326, always_xy=True)
    footprints = []
    for feature in provenance["footprint_metadata"]["features"]:
        if str(feature["attributes"].get("SRC_DATE")) != provenance["reference_point_date"].replace("-", ""):
            continue
        polygon = Polygon()
        for ring in feature["geometry"]["rings"]:
            polygon = polygon.symmetric_difference(Polygon(ring).buffer(0))
        footprints.append(polygon)
    footprint = unary_union(footprints)
    reviewed = read_csv(packet / "blind_review.csv")
    image = np.asarray(Image.open(packet / "reference_imagery.jpg"))
    image_transform = ~Affine(*summary["reference_export_transform"][:6])
    fig, axes = plt.subplots(2, 5, figsize=(17, 7))
    for row, axis in zip(reviewed, axes.flat, strict=True):
        x, y = grid * (int(row["sentinel_pixel_col"]), int(row["sentinel_pixel_row"]))
        # One-pixel stress test around the fitted transform. This is not a measured error bound.
        bounds = box(x-translation[0]-10, y-translation[1]-20,
                     x-translation[0]+20, y-translation[1]+10)
        shifted = Polygon([to_wgs.transform(*point) for point in bounds.exterior.coords])
        pixels = [image_transform * point for point in shifted.exterior.coords]
        axis.imshow(image)
        axis.set_xlim(min(p[0] for p in pixels)-12, max(p[0] for p in pixels)+12)
        axis.set_ylim(max(p[1] for p in pixels)+12, min(p[1] for p in pixels)-12)
        for dx in (-10, 0, 10):
            for dy in (-10, 0, 10):
                left = x - translation[0] + dx
                top = y - translation[1] + dy
                corners = box(left, top-10, left+10, top).exterior.coords
                polygon = [image_transform * to_wgs.transform(*point) for point in corners]
                axis.add_patch(PlotPolygon(polygon, fill=False, edgecolor="red" if dx == dy == 0 else "cyan",
                                           linewidth=1.6 if dx == dy == 0 else 0.75))
        axis.set_title(row["sample_id"].rsplit("-", 1)[-1])
        axis.axis("off")
        suffix = row["sample_id"].rsplit("-", 1)[-1]
        row.update(stress_test_axis_offset_m=10, shifted_full_cells_inside_dated_footprint=footprint.covers(shifted),
                   shift_visual_evidence=interpretation[suffix],
                   class_stability="non_sand_at_nine_test_positions" if suffix == stable_cell else "mixed_or_unclear",
                   revised_label=row["reference_label"])
    fig.suptitle(f"{provenance['site']} | {provenance['reference_point_date']} | fitted cell (red), ±10 m test shifts (cyan)")
    fig.tight_layout()
    fig.savefig(packet / "cell_shift_footprints.png", dpi=160)
    plt.close(fig)
    write_csv(packet / "cell_shift_review.csv", reviewed, list(reviewed[0]))


if __name__ == "__main__":
    main()
