"""Prepare a blind, human-review packet for the unused Salwa s0030 site.

The packet intentionally contains no classifier predictions and makes no
independent-label or registration claim.  It captures dated reference imagery,
provider footprint metadata, the matched Sentinel catalogue acquisition, and
preselected spatial blocks for a cleared reviewer.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import Point, Polygon, mapping

from mheel.io import sha256, write_csv, write_json


SITE = "ahsa_salwa-s0030"
REFERENCE_DATE = "2024-08-28"
SENTINEL_DATE = "2024-08-29"
SENTINEL_SCENE = "S2B_MSIL2A_20240829T071619_N0511_R006_T39RUH_20240829T105244"
OUT = Path("outputs/review/salwa_s0030_independent_candidate")
SERVICE = "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"


def prepare(site, reference_date, sentinel_date, scene, out):
    SITE, REFERENCE_DATE, SENTINEL_DATE, SENTINEL_SCENE, OUT = (
        site, reference_date, sentinel_date, scene, out)
    OUT.mkdir(parents=True, exist_ok=True)
    buffers = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m")
    row = buffers.set_index("segment_id").loc[SITE]
    buffer_utm = row.geometry
    buffer_wgs84 = gpd.GeoSeries([buffer_utm], crs=buffers.crs).to_crs(4326).iloc[0]
    minx, miny, maxx, maxy = buffer_wgs84.bounds

    # Preselect separated blocks before any classifier output is consulted.
    line = gpd.read_file("data/processed/geometry.gpkg", layer="segments_1km").set_index("segment_id").loc[SITE].geometry
    fractions = (0.12, 0.30, 0.48, 0.66, 0.84)
    offsets = (-120.0, 120.0)
    candidates = []
    to_wgs84 = gpd.GeoSeries(crs=buffers.crs)
    for block_no, fraction in enumerate(fractions, 1):
        center = line.interpolate(fraction, normalized=True)
        for offset_no, offset in enumerate(offsets, 1):
            # A deterministic north/south displacement keeps blocks separated;
            # reviewer must reject any point that falls on an ambiguous boundary.
            point = Point(center.x, center.y + offset)
            if not buffer_utm.covers(point):
                continue
            geographic = gpd.GeoSeries([point], crs=buffers.crs).to_crs(4326).iloc[0]
            candidates.append({
                "sample_id": f"{SITE}-B{block_no:02d}P{offset_no:02d}",
                "segment_id": SITE,
                "block_id": f"B{block_no:02d}",
                "longitude": geographic.x,
                "latitude": geographic.y,
                "reference_date": REFERENCE_DATE,
                "sentinel_date": SENTINEL_DATE,
                "sentinel_scene_id": SENTINEL_SCENE,
                "sentinel_pixel_row": "",
                "sentinel_pixel_col": "",
                "reference_label": "",
                "label_justification": "",
                "confidence": "",
                "reviewer": "",
                "approval_status": "pending_independent_review",
                "registration_status": "pending_stable_feature_check",
            })

    footprint_response = requests.get(
        SERVICE + "/0/query",
        params={
            "f": "json", "geometry": f"{minx},{miny},{maxx},{maxy}",
            "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "returnGeometry": "true",
            "outFields": "OBJECTID,SRC_DATE,SRC_RES,SRC_ACC,SRC_DESC,MinMapLevel,MaxMapLevel",
        }, timeout=30,
    )
    footprint_response.raise_for_status()
    footprint = footprint_response.json()
    dated_polygons = []
    for feature in footprint.get("features", []):
        if feature.get("attributes", {}).get("SRC_DATE") != int(REFERENCE_DATE.replace("-", "")):
            continue
        for ring in feature.get("geometry", {}).get("rings", []):
            dated_polygons.append(Polygon(ring).buffer(0))
    footprint_covers_all_candidates = bool(dated_polygons) and all(
        any(polygon.covers(Point(row["longitude"], row["latitude"])) for polygon in dated_polygons)
        for row in candidates
    )

    image_path = OUT / "reference_imagery.jpg"
    export = None
    for size in ("1600,900", "1200,900", "800,600"):
        export_response = requests.get(
            SERVICE + "/export",
            params={
            "f": "json", "bbox": f"{minx},{miny},{maxx},{maxy}", "bboxSR": 4326,
            "imageSR": 4326, "size": size, "format": "jpg", "transparent": "false",
            }, timeout=20,
        )
        if export_response.status_code >= 500:
            continue
        export_response.raise_for_status()
        payload = export_response.json()
        if payload.get("href") and payload.get("extent"):
            export = payload
            break
    if export is None:
        raise ValueError(f"Esri export returned no usable image URL and extent after three sizes (last HTTP {export_response.status_code})")
    image_response = requests.get(export["href"], timeout=60)
    image_response.raise_for_status()
    if not image_response.headers.get("Content-Type", "").startswith("image/"):
        raise ValueError("reference export did not return an image")
    image_path.write_bytes(image_response.content)
    write_json(OUT / "reference_export_metadata.json", export)

    acquired = date.fromisoformat(SENTINEL_DATE)
    quarter = f"{acquired.year}Q{(acquired.month - 1) // 3 + 1}"
    inventory_path = Path("outputs/satellite/archive_inventory") / SITE.rsplit("-", 1)[0] / f"{quarter}.json"
    inventory = json.loads(inventory_path.read_text())
    matches = [s for s in inventory["scenes"] if s["scene_id"] == SENTINEL_SCENE and SITE in s["segment_ids"]]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one exact catalogue match, found {len(matches)}")

    fields = list(candidates[0])
    write_csv(OUT / "blind_labels.csv", candidates, fields)
    write_json(OUT / "blind_points.geojson", {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature", "geometry": mapping(Point(r["longitude"], r["latitude"])),
            "properties": {k: v for k, v in r.items() if k not in ("longitude", "latitude")},
        } for r in candidates],
    })
    write_json(OUT / "provenance.json", {
        "site": SITE,
        "role": "unused_active_corridor_independent_assessment_candidate",
        "prepared_utc": datetime.now(timezone.utc).isoformat(),
        "reference_provider": "Esri World Imagery",
        "reference_service": SERVICE,
        "reference_access_class": "public_preview_for_review; licensing must be checked before redistribution",
        "reference_point_date": REFERENCE_DATE,
        "reference_image_sha256": sha256(image_path),
        "reference_image_bytes": image_path.stat().st_size,
        "footprint_metadata": footprint,
        "sentinel_scene": matches[0],
        "sentinel_inventory": str(inventory_path),
        "sentinel_inventory_sha256": sha256(inventory_path),
        "date_gap_days": abs((acquired - date.fromisoformat(REFERENCE_DATE)).days),
        "candidate_count": len(candidates),
        "prediction_blind": True,
        "reference_footprint_coverage_status": (
            f"verified_{REFERENCE_DATE}_polygon_covers_all_candidates"
            if footprint_covers_all_candidates else "failed_or_mixed_date_coverage"
        ),
        "local_registration_status": "pending; stable features must be checked against the decoded Sentinel grid",
        "independent_labels_status": "pending",
        "scientific_approval_status": "not_approved",
    })
    (OUT / "README.md").write_text(
        f"# {SITE} blind reference review\n\n"
        "This is an unused active-corridor assessment candidate. The saved reference preview is dated "
        f"{REFERENCE_DATE} in the provider metadata and the exact project-catalogued Sentinel-2 scene is dated "
        f"{SENTINEL_DATE}. No classifier predictions are included.\n\n"
        "A cleared reviewer must first confirm that the dated footprint covers each point and use stable "
        "road/building features to measure local registration against the decoded Sentinel 10 m grid. "
        "Populate pixel row/column only after that check. Label each point sand, non_sand, or uncertain, "
        "add a justification and confidence, and retain uncertain points without scoring them. This packet "
        "does not constitute independent approval.\n"
    )
    print(f"prepared {len(candidates)} blind candidates in {OUT}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh-screen", type=Path)
    parser.add_argument("--site", help="prepare only this site from the screening inventory")
    args = parser.parse_args()
    if args.fresh_screen is None:
        prepare(SITE, REFERENCE_DATE, SENTINEL_DATE, SENTINEL_SCENE, OUT)
    else:
        failures = {}
        for record in json.loads(args.fresh_screen.read_text()):
            if args.site and record["segment"] != args.site:
                continue
            matches = [match for match in record["nearest_catalogue_matches"] if match["gap_days"] <= 2]
            if matches:
                match = min(matches, key=lambda item: item["gap_days"])
                site = record["segment"]
                packet = args.fresh_screen.parent / site
                if all((packet / name).is_file() for name in
                       ("reference_imagery.jpg", "reference_export_metadata.json", "provenance.json", "blind_labels.csv")):
                    continue
                try:
                    prepare(site, match["reference_point_date"], match["sentinel_date"], match["product"],
                            packet)
                except (requests.RequestException, ValueError) as exc:
                    failures[site] = str(exc)
        write_json(args.fresh_screen.parent / "packet_failures.json", failures)
