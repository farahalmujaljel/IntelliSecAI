"""Screen unused segments of both paper roads for dated reference coverage.

For every segment not used by an earlier reference screen, the dated source
footprints of the reference basemap that intersect its 200 m buffer are
queried. A site is a candidate when one footprint covers the whole buffer and
a catalogued Sentinel-2 L2A scene of the same segment lies within three days
of the footprint date. No imagery or mapper output is opened here.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import Polygon

from mheel.io import write_csv, write_json

from mheel.reference_validation import reference_footprints

OUT = Path("outputs/review/reference_validation/site_screen")
# Sites used by earlier screens, reviews or development work (docs/implementation_status.md,
# scripts/screen_cross_corridor_references.py). They are never reused for assessment.
USED = {
    "ahsa_salwa": {10, 20, 30, 41, 45, 50, 65, 73, 80, 120, 140},
    "batha_haradh": {20, 40, 58, 59, 75, 100, 122, 137, 150, 154, 188, 200, 235, 248, 252, 254, 261},
}
MAX_DAYS = 3


def footprint_polygon(feature):
    rings = feature["geometry"]["rings"]
    return Polygon(rings[0], rings[1:])


def screen(segment_id, buffer_wgs84, session):
    record = {"segment_id": segment_id}
    try:
        features = reference_footprints(buffer_wgs84.bounds, session)
    except (requests.RequestException, ValueError) as error:
        return {**record, "status": f"metadata error: {error}"}
    covering = [f for f in features if footprint_polygon(f).contains(buffer_wgs84)]
    record["footprints_intersecting"] = len(features)
    if not covering:
        return {**record, "status": "no single dated footprint covers the buffer"}
    best = max(covering, key=lambda f: f["attributes"]["SRC_DATE"] or 0)
    a = best["attributes"]
    raw = str(a["SRC_DATE"])
    record.update(status="covered", reference_date=f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}", reference_source=a["SRC_DESC"],
                  reference_resolution_m=a["SRC_RES"], reference_accuracy_m=a["SRC_ACC"],
                  footprint_objectid=a["OBJECTID"], covering_footprints=len(covering))
    return record


def nearest_scene(record, root):
    day = date.fromisoformat(record["reference_date"])
    corridor = record["segment_id"].split("-")[0]
    path = root / "outputs/satellite/archive_inventory" / corridor / f"{day.year}Q{(day.month - 1) // 3 + 1}.json"
    if not path.is_file():
        return {**record, "status": "reference date outside the archive period"}
    best = None
    for scene in json.loads(path.read_text())["scenes"]:
        if record["segment_id"] not in scene["segment_ids"]:
            continue
        gap = (date.fromisoformat(scene["acquisition_utc"][:10]) - day).days
        if abs(gap) <= MAX_DAYS and (best is None or abs(gap) < abs(best[0])):
            best = (gap, scene["scene_id"])
    if best is None:
        return {**record, "status": f"no catalogued scene within {MAX_DAYS} days"}
    return {**record, "status": "candidate", "sentinel_gap_days": best[0], "sentinel_scene_id": best[1]}


def main():
    root = Path.cwd()
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m")
    buffers = buffers[buffers.corridor_id.isin(USED)]
    unused = buffers[[int(s.split("-s")[1]) not in USED[c] for s, c in zip(buffers.segment_id, buffers.corridor_id)]]
    wgs = unused.to_crs(4326).set_index("segment_id").geometry
    with requests.Session() as session, ThreadPoolExecutor(8) as pool:
        records = list(pool.map(lambda item: screen(item[0], item[1], session), wgs.items()))
    records = [nearest_scene(r, root) if r["status"] == "covered" else r for r in records]
    fields = ["segment_id", "status", "reference_date", "reference_source", "reference_resolution_m",
              "reference_accuracy_m", "footprint_objectid", "covering_footprints", "footprints_intersecting",
              "sentinel_gap_days", "sentinel_scene_id"]
    write_csv(OUT / "dated_coverage.csv", records, fields)
    summary = {"screened": len(records), "excluded_previously_used": {c: sorted(v) for c, v in USED.items()},
               "status_counts": {}, "max_sentinel_gap_days": MAX_DAYS}
    for r in records:
        key = f"{r['segment_id'].split('-')[0]}: {r['status'] if not r['status'].startswith('metadata') else 'metadata error'}"
        summary["status_counts"][key] = summary["status_counts"].get(key, 0) + 1
    write_json(OUT / "dated_coverage_summary.json", summary)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
