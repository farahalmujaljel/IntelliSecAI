"""Screen four preassigned segments using single public reference previews."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
from math import asinh, pi, radians, tan
from pathlib import Path
from tempfile import mkdtemp

import geopandas as gpd
import requests

from mheel.io import sha256, write_json
from reproduce_cross_corridor_pilot import OUT


# Assignment precedes imagery and any model outputs. Never promote the old holdout.
SITES = {
    "ahsa_salwa-s0030": "development_candidate",
    "batha_haradh-s0154": "development_candidate",
    "abqaiq_salasil-s0025": "development_candidate",
    "ahsa_riyadh-s0150": "reserved_evaluation_candidate",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--paper-assessment", action="store_true")
    parser.add_argument("--batha-landmarks", action="store_true")
    parser.add_argument("--targeted-two-class", action="store_true")
    parser.add_argument("--sand-fronts", action="store_true")
    args = parser.parse_args()
    # Fixed chainage samples away from the previously reviewed sites.
    sites = ({site: "reserved_evaluation_candidate" for site in (
        "ahsa_salwa-s0020", "ahsa_salwa-s0080", "ahsa_salwa-s0120",
        "batha_haradh-s0040", "batha_haradh-s0100", "batha_haradh-s0200",
    )} if args.paper_assessment else SITES)
    out = OUT / "fresh_assessment" if args.paper_assessment else OUT
    if args.batha_landmarks:
        # Largest deviations from endpoint chords, spaced along the corridor.
        sites = {f"batha_haradh-s{index:04d}": "reserved_evaluation_candidate"
                 for index in (261, 254, 137, 122, 188, 58)}
        out = OUT / "batha_landmark_screen"
    if args.targeted_two_class:
        sites = dict.fromkeys(
            ("ahsa_salwa-s0010", "ahsa_salwa-s0041", "ahsa_salwa-s0065",
             "batha_haradh-s0020", "batha_haradh-s0075", "batha_haradh-s0235"),
            "targeted_two_class_screen_candidate",
        )
        out = OUT / "targeted_two_class_screen"
    if args.sand_fronts:
        # Screen near candidate dune fields and toward developed endpoints for fixed features.
        sites = dict.fromkeys(("ahsa_salwa-s0045", "ahsa_salwa-s0073", "ahsa_salwa-s0140",
                               "batha_haradh-s0059", "batha_haradh-s0248", "batha_haradh-s0252"),
                              "sand_and_landmark_screen_candidate")
        out = OUT / "sand_front_screen"
    out.mkdir(parents=True, exist_ok=True)
    buffers = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id")
    assert len(buffers) == buffers.index.nunique() == 789
    reserves = [s for s, role in sites.items() if role == "reserved_evaluation_candidate"]
    evaluation = buffers.loc[reserves[0] if reserves else next(iter(sites))].geometry
    scratch = Path(mkdtemp(prefix="mheel-cross-corridor-",
                           dir=out if out != OUT else "/private/tmp"))

    def screen(item):
        site, role = item
        polygon = buffers.loc[site].geometry
        geographic = buffers.loc[[site]].to_crs(4326).geometry.iloc[0]
        p = geographic.representative_point()
        lon, lat = p.x, p.y
        record = dict(segment=site, role=role, longitude=lon, latitude=lat,
                      distance_to_evaluation_buffer_m=round(evaluation.distance(polygon), 2),
                      overlaps_evaluation_buffer=polygon.intersects(evaluation) if site not in reserves else False,
                      reference_footprints_verified=0, confirmed_sand=0, confirmed_non_sand=0,
                      uncertain=0, labels_prepared=False)
        base = "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
        try:
            r = requests.get(base + "/0/query", params={
                "f": "json", "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint",
                "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                "outFields": "OBJECTID,SRC_DATE,SRC_RES,SRC_ACC,SRC_DESC,MinMapLevel,MaxMapLevel",
                "returnGeometry": "false"}, timeout=10)
            payload = r.json()
            record["metadata_http"] = r.status_code
            record["metadata_error"] = payload.get("error", {}).get("code")
            record["point_metadata"] = [f["attributes"] for f in payload.get("features", [])]
        except (requests.RequestException, ValueError) as exc:
            record["metadata_error"] = type(exc).__name__
        z = 17
        x = int((lon + 180) / 360 * 2**z)
        y = int((1 - asinh(tan(radians(lat))) / pi) / 2 * 2**z)
        record["tile_url"] = f"{base}/tile/{z}/{y}/{x}"
        try:
            r = requests.get(record["tile_url"], timeout=10)
            record["preview_http"] = r.status_code
            if r.ok and r.headers.get("Content-Type", "").startswith("image/"):
                path = scratch / f"{site}.jpg"
                path.write_bytes(r.content)
                record.update(preview_path=str(path), preview_sha256=sha256(path))
        except requests.RequestException as exc:
            record["preview_error"] = type(exc).__name__
        corridor = site.rsplit("-", 1)[0]
        inv = Path("outputs/satellite/archive_inventory") / corridor
        scenes = [(r["scene_id"], date.fromisoformat(r["acquisition_utc"][:10]))
                  for path in sorted(inv.glob("*.json"))
                  for r in json.loads(path.read_text())["scenes"] if site in r["segment_ids"]]
        record["catalogued_scenes_2021_2025"] = len({s for s, _ in scenes})
        matches = []
        for metadata in record.get("point_metadata", []):
            raw = str(metadata.get("SRC_DATE"))
            if len(raw) != 8 or not raw.isdecimal():
                continue
            if not (metadata.get("MinMapLevel", 0) <= z <= metadata.get("MaxMapLevel", 0)):
                continue
            reference = date.fromisoformat(f"{raw[:4]}-{raw[4:6]}-{raw[6:]}")
            candidates = sorted((abs((d-reference).days), d.isoformat(), s) for s, d in scenes)
            if candidates:
                gap, acquired, scene = candidates[0]
                matches.append(dict(reference_point_date=reference.isoformat(), sentinel_date=acquired,
                                    gap_days=gap, product=scene))
        record["nearest_catalogue_matches"] = matches
        return record

    with ThreadPoolExecutor(max_workers=4) as pool:
        records = list(pool.map(screen, sites.items()))
    write_json(out / "reference_screen.json", records)
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
