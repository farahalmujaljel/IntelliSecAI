"""Reviewer-only bundle for the blinded 608-cell human review.

    .venv/bin/python scripts/build_reviewer_bundle.py

Reviewers get only what they need to label: the protocol, the blank sheet,
the cell table, the review page, and the cell outlines to overlay on the
dated reference imagery viewed online in an Esri viewer. The bundle holds no
exported Esri imagery (the chips), no sealed key, no technical labels and no
mapper output; build_reviewer_bundle refuses to pack any of those.

cells_registered.geojson has two polygons per cell in WGS84:
  kind=registered_cell  the 10 m Sentinel-2 cell moved by the site's
                        registration shift onto the reference image
  kind=envelope         every position the cell could occupy given the
                        registration uncertainty (the box reviewers judge)
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pandas as pd
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.human_review import LEAK_COLUMNS  # noqa: E402

PKG = ROOT / "outputs/review/reference_validation/human_review"
OUT = ROOT / "outputs/transfer/human_review_reviewer_bundle_2026-12-16.zip"
ALLOWED = ("README.md", "review_sheet.csv", "cells.csv", "cells.geojson", "cells_registered.geojson",
           "review.html", "reference_currency.json")


def span(text: str) -> tuple[float, float]:
    lo, hi = str(text).split("..")
    return float(lo), float(hi)


def polygons(cells: pd.DataFrame) -> tuple[list[dict], pd.DataFrame]:
    to_wgs = Transformer.from_crs(32639, 4326, always_xy=True)
    ring = lambda x0, y0, x1, y1: [list(to_wgs.transform(x, y)) for x, y in
                                   ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))]
    features, centres = [], []
    for c in cells.itertuples():
        x0, y0 = c.x_centre_utm39n - 5, c.y_centre_utm39n - 5
        dx, dy = c.registration_shift_east_m, c.registration_shift_north_m
        ex, ey = span(c.envelope_east_m), span(c.envelope_north_m)
        props = {"reference_id": c.reference_id, "segment_id": c.segment_id, "reference_date": c.reference_date}
        features.append({"type": "Feature", "properties": {**props, "kind": "registered_cell"},
                         "geometry": {"type": "Polygon", "coordinates": [ring(x0 + dx, y0 + dy, x0 + 10 + dx, y0 + 10 + dy)]}})
        features.append({"type": "Feature", "properties": {**props, "kind": "envelope"},
                         "geometry": {"type": "Polygon", "coordinates": [ring(x0 + ex[0], y0 + ey[0], x0 + 10 + ex[1], y0 + 10 + ey[1])]}})
        lon, lat = to_wgs.transform(c.x_centre_utm39n + dx, c.y_centre_utm39n + dy)
        centres.append((round(lat, 7), round(lon, 7)))
    out = cells.copy()
    out["registered_latitude"], out["registered_longitude"] = zip(*centres)
    return features, out


def main() -> int:
    reviewer = PKG / "reviewer"
    cells = pd.read_csv(reviewer / "cells.csv")
    leaks = [c for c in cells.columns if c in LEAK_COLUMNS]
    if leaks:
        raise SystemExit(f"cells.csv carries columns that would unblind reviewers: {leaks}")
    features, cells = polygons(cells)
    (reviewer / "cells_registered.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    page = reviewer / "review.html"
    template = (ROOT / "scripts/human_review_template.html").read_text()
    from mheel.human_review import LABELS, SURFACES
    payload = cells.drop(columns=["footprint_wkt_epsg32639"]).assign(chip="")
    page.write_text(template.replace("__CELLS__", json.dumps(payload.to_dict("records")))
                    .replace("__LABELS__", json.dumps(LABELS))
                    .replace("__SURFACES__", json.dumps([s for s in SURFACES if s])))
    (reviewer / "README.md").write_text((ROOT / "docs/human_review_protocol.md").read_text())
    currency = PKG / "reference_currency.json"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ALLOWED:
            path = currency if name == "reference_currency.json" else reviewer / name
            if path.exists():
                z.write(path, f"human_review_reviewer_bundle/{name}")
    names = zipfile.ZipFile(OUT).namelist()
    banned = [n for n in names if any(b in n for b in ("sealed", "key.csv", "chips/", "blind_labels", "predictions", ".png"))]
    if banned:
        OUT.unlink()
        raise SystemExit(f"refusing to ship {banned}")
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()
    OUT.with_suffix(".zip.sha256").write_text(f"{digest}  {OUT.name}\n")
    print(json.dumps({"bundle": str(OUT.relative_to(ROOT)), "files": names, "bytes": OUT.stat().st_size, "sha256": digest}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
