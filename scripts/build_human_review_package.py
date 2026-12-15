"""Build the blinded human-review package for the registered reference cells.

All 608 candidate cells of the six registered sites are included, not only the
185 that received a technical sand/non-sand label, so the package does not
reveal which cells the technical annotator found certain. Cells are shuffled
with a fixed seed and given neutral ids (RV-0001...). The reviewer folder holds
no technical label, rationale or mapper output; the id-to-cell key is written
to a separate ``sealed`` folder that reviewers should not open.

Outputs under outputs/review/reference_validation/human_review/:
  reviewer/cells.csv, cells.geojson   cell footprint, coordinates, imagery dates/provenance, registration envelope
  reviewer/review_sheet.csv           blank sheet, one per reviewer (copy before filling)
  reviewer/review.html                local viewer that fills and exports the sheet
  reviewer/README.md                  instructions and label definitions
  chips/RV-xxxx.png                   reference (left) and Sentinel-2 (right) chip; Esri imagery, stays local
  sealed/key.csv                      reference_id -> technical cell_id (open only after human labels are final)
  package.json                        seed, counts, source checksums
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.human_review import LABELS, REVIEW_COLUMNS, SURFACES  # noqa: E402

SITES = ROOT / "outputs/review/reference_validation/sites"
OUT = ROOT / "outputs/review/reference_validation/human_review"
SEED = 20261215
HALF_M = 50          # chip half-width around the registered cell
SCALE = 3            # chip pixels per metre (reference is 1 m)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def envelope(registration: dict) -> dict:
    dx, dy = registration["dx_east_m"], registration["dy_north_m"]
    tdx = [t["dx_m"] for t in registration["tile_shifts"]]
    tdy = [t["dy_m"] for t in registration["tile_shifts"]]
    return {"x": [min(dx - 10, *tdx), max(dx + 10, *tdx)], "y": [min(dy - 10, *tdy), max(dy + 10, *tdy)]}


def quarter(date: str) -> str:
    return f"{date[:4]}Q{(int(date[5:7]) - 1) // 3 + 1}"


def chip(site: Path, meta: dict, cell: pd.Series, out: Path) -> None:
    ref = Image.open(site / meta["reference"]["image"]).convert("RGB")
    rl, _, _, rt = meta["reference"]["bbox"]
    px = meta["reference"]["pixel_m"]
    dx, dy = meta["registration"]["dx_east_m"], meta["registration"]["dy_north_m"]
    env = meta["envelope"]
    cx, cy = cell.x_centre + dx, cell.y_centre + dy
    box = [int((cx - HALF_M - rl) / px), int((rt - (cy + HALF_M)) / px),
           int((cx + HALF_M - rl) / px), int((rt - (cy - HALF_M)) / px)]
    left = ref.crop(box).resize((2 * HALF_M * SCALE, 2 * HALF_M * SCALE), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(left)
    to = lambda x, y: ((x - (cx - HALF_M)) * SCALE, ((cy + HALF_M) - y) * SCALE)
    x0, y1 = cell.x_centre - 5, cell.y_centre + 5
    draw.rectangle([to(x0 + env["x"][0], y1 + env["y"][1]), to(x0 + 10 + env["x"][1], y1 - 10 + env["y"][0])],
                   outline=(0, 255, 255), width=2)
    draw.rectangle([to(x0 + dx, y1 + dy), to(x0 + 10 + dx, y1 - 10 + dy)], outline=(255, 255, 0), width=2)
    # Sentinel-2 true colour over the same ground (unshifted Sentinel grid)
    s2 = meta["s2"]
    gl, _, _, gt = meta["sentinel"]["grid_bounds"]
    c0 = int(round((cell.x_centre - HALF_M - gl) / 10))
    r0 = int(round((gt - (cell.y_centre + HALF_M)) / 10))
    n = 2 * HALF_M // 10
    rgb = np.zeros((n, n, 3), dtype="uint8")
    rows, cols = s2["red"].shape
    for i, band in enumerate(("red", "green", "blue")):
        window = np.full((n, n), np.nan, dtype="float32")
        rr = slice(max(r0, 0), min(r0 + n, rows))
        cc = slice(max(c0, 0), min(c0 + n, cols))
        window[rr.start - r0:rr.stop - r0, cc.start - c0:cc.stop - c0] = s2[band][rr, cc]
        lo, hi = meta["stretch"][band]
        rgb[..., i] = np.clip((np.nan_to_num(window, nan=lo) - lo) / (hi - lo) * 255, 0, 255).astype("uint8")
    right = Image.fromarray(rgb).resize((2 * HALF_M * SCALE, 2 * HALF_M * SCALE), Image.Resampling.NEAREST)
    d2 = ImageDraw.Draw(right)
    t2 = lambda x, y: ((x - (cell.x_centre - HALF_M)) * SCALE, ((cell.y_centre + HALF_M) - y) * SCALE)
    d2.rectangle([t2(x0, y1), t2(x0 + 10, y1 - 10)], outline=(255, 255, 0), width=2)
    sheet = Image.new("RGB", (left.width * 2 + 8, left.height), (255, 255, 255))
    sheet.paste(left, (0, 0))
    sheet.paste(right, (left.width + 8, 0))
    sheet.save(out)


def main() -> None:
    to_wgs = Transformer.from_crs(32639, 4326, always_xy=True)
    rows, key, sources = [], [], {}
    for site in sorted(p for p in SITES.iterdir() if p.is_dir()):
        meta = {name: json.loads((site / f"{name}.json").read_text())
                for name in ("reference", "registration", "sentinel", "footprint")}
        meta["envelope"] = envelope(meta["registration"])
        s2 = np.load(site / "sentinel.npz")
        meta["s2"] = {k: s2[k] for k in ("red", "green", "blue")}
        valid = s2["valid"]
        meta["stretch"] = {b: tuple(float(v) for v in np.nanpercentile(a[valid], [2, 98])) for b, a in meta["s2"].items()}
        footprint = meta["footprint"]["covering_footprints"][0]
        ref_date = str(footprint["SRC_DATE"])
        ref_date = f"{ref_date[:4]}-{ref_date[4:6]}-{ref_date[6:]}"
        scene = meta["sentinel"]["scene_id"]
        s2_date = f"{scene[11:15]}-{scene[15:17]}-{scene[17:19]}"
        corridor, segment = site.name.split("-")
        cells = pd.read_csv(site / "candidate_cells.csv")
        sources[site.name] = {f: sha(site / f) for f in ("candidate_cells.csv", "reference.json", "registration.json",
                                                         "sentinel.json", "sentinel.npz", "footprint.json")}
        for _, cell in cells.iterrows():
            x0, y0 = cell.x_centre - 5, cell.y_centre - 5
            corners = [(x0, y0), (x0 + 10, y0), (x0 + 10, y0 + 10), (x0, y0 + 10), (x0, y0)]
            rows.append({
                "_site": site, "_meta": meta, "_cell": cell,
                "corridor_id": corridor, "segment_id": site.name, "quarter": quarter(s2_date),
                "longitude": round(float(cell.longitude), 7), "latitude": round(float(cell.latitude), 7),
                "x_centre_utm39n": float(cell.x_centre), "y_centre_utm39n": float(cell.y_centre),
                "footprint_wkt_epsg32639": "POLYGON((" + ", ".join(f"{x:.0f} {y:.0f}" for x, y in corners) + "))",
                "_wgs_corners": [list(to_wgs.transform(x, y)) for x, y in corners],
                "reference_date": ref_date, "reference_sensor": footprint["SRC_DESC"],
                "reference_resolution_m": footprint["SRC_RES"], "reference_reported_accuracy_m": footprint["SRC_ACC"],
                "reference_source": "Esri World Imagery (" + footprint["SRC_DESC"] + "), zoom 17 tiles, ~1.1 m",
                "reference_tiles_sha256": meta["reference"]["tiles_sha256"],
                "sentinel_date": s2_date, "sentinel_scene_id": scene,
                "sentinel_processing": meta["sentinel"].get("baseline", ""),
                "days_between_reference_and_sentinel": abs((pd.Timestamp(ref_date) - pd.Timestamp(s2_date)).days),
                "registration_shift_east_m": meta["registration"]["dx_east_m"],
                "registration_shift_north_m": meta["registration"]["dy_north_m"],
                "registration_ncc": round(meta["registration"]["ncc"], 3),
                "envelope_east_m": f"{meta['envelope']['x'][0]}..{meta['envelope']['x'][1]}",
                "envelope_north_m": f"{meta['envelope']['y'][0]}..{meta['envelope']['y'][1]}",
                "technical_cell_id": cell.cell_id,
            })
    random.Random(SEED).shuffle(rows)
    (OUT / "reviewer").mkdir(parents=True, exist_ok=True)
    (OUT / "chips").mkdir(parents=True, exist_ok=True)
    (OUT / "sealed").mkdir(parents=True, exist_ok=True)
    public, features = [], []
    for i, row in enumerate(rows, 1):
        rid = f"RV-{i:04d}"
        chip(row["_site"], row["_meta"], row["_cell"], OUT / "chips" / f"{rid}.png")
        key.append({"reference_id": rid, "technical_cell_id": row["technical_cell_id"], "site": row["_site"].name})
        rec = {"reference_id": rid, **{k: v for k, v in row.items() if not k.startswith("_") and k != "technical_cell_id"},
               "chip": f"../chips/{rid}.png"}
        public.append(rec)
        features.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [row["_wgs_corners"]]},
                         "properties": {k: rec[k] for k in ("reference_id", "corridor_id", "segment_id",
                                                            "reference_date", "sentinel_date")}})
    cells = pd.DataFrame(public)
    cells.to_csv(OUT / "reviewer/cells.csv", index=False)
    (OUT / "reviewer/cells.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    sheet = cells[["reference_id", "corridor_id", "segment_id", "quarter", "reference_date", "sentinel_date"]].copy()
    for column in REVIEW_COLUMNS:
        if column not in sheet:
            sheet[column] = ""
    sheet["review_status"] = "pending"
    sheet[REVIEW_COLUMNS].to_csv(OUT / "reviewer/review_sheet.csv", index=False)
    pd.DataFrame(key).to_csv(OUT / "sealed/key.csv", index=False)
    template = (ROOT / "scripts/human_review_template.html").read_text()
    payload = json.dumps(cells.drop(columns=["footprint_wkt_epsg32639"]).to_dict("records"))
    html = (template.replace("__CELLS__", payload).replace("__LABELS__", json.dumps(LABELS))
            .replace("__SURFACES__", json.dumps([s for s in SURFACES if s])))
    (OUT / "reviewer/review.html").write_text(html)
    (OUT / "reviewer/README.md").write_text((ROOT / "docs/human_review_protocol.md").read_text())
    package = {"seed": SEED, "cells": len(cells), "sites": len(sources),
               "cells_by_site": cells.segment_id.value_counts().sort_index().to_dict(),
               "sources_sha256": sources, "sealed_key_sha256": sha(OUT / "sealed/key.csv"),
               "review_sheet_sha256": sha(OUT / "reviewer/review_sheet.csv"),
               "blinding": "no technical label, rationale or mapper output in reviewer/; ids shuffled; key sealed",
               "imagery_note": "chips/ contains Esri World Imagery crops: local use only, not transferred; "
                               "rebuild with this script after re-registering the sites"}
    (OUT / "package.json").write_text(json.dumps(package, indent=2) + "\n")
    print(json.dumps({k: package[k] for k in ("cells", "sites", "cells_by_site")}, indent=2))


if __name__ == "__main__":
    main()
