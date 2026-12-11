from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import mapping, shape
from urllib.parse import urlparse

from .io import write_csv, write_json


def inventory_archive_scenes(config: dict, root: Path) -> dict:
    """Inventory catalogue coverage independently of raster acquisition."""
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m").to_crs(4326)
    periods = pd.period_range(config["archive"]["start"], config["archive"]["end"], freq="Q")
    endpoint = config["sources"]["sentinel_stac"].rstrip("/") + "/search"
    output = root / config["paths"]["outputs"] / "satellite" / "archive_inventory"
    summary = []
    with requests.Session() as session:
        for corridor in config["corridors"]:
            key = corridor["id"]
            selected = buffers[buffers.corridor_id == key]
            footprint = selected.union_all()
            for quarter in periods:
                path = output / key / f"{quarter}.json"
                if path.exists():
                    import json
                    cached = json.loads(path.read_text())
                    if cached["summary"]["status"] == "catalogue_complete":
                        summary.append(cached["summary"])
                        continue
                payload = {
                    "collections": [config["sources"]["sentinel_collection"]],
                    "bbox": list(footprint.bounds),
                    "datetime": f"{quarter.start_time:%Y-%m-%d}T00:00:00Z/{quarter.end_time:%Y-%m-%d}T23:59:59Z",
                    "query": {"eo:cloud_cover": {"lte": config["pilot"]["max_cloud_percent"]}},
                    "limit": 100,
                }
                items = {}
                segments = set()
                result = {"corridor_id": key, "quarter": str(quarter), "segments": len(selected)}
                try:
                    url, method, body = endpoint, "POST", payload
                    for _ in range(100):
                        if urlparse(url).netloc != urlparse(endpoint).netloc:
                            raise ValueError("unexpected pagination host")
                        response = session.request(method, url, json=body, timeout=(15, 90))
                        response.raise_for_status()
                        page = response.json()
                        for item in page["features"]:
                            geometry = shape(item["geometry"])
                            if item["id"] in items or not footprint.intersects(geometry):
                                continue
                            ids = selected.loc[selected.intersects(geometry), "segment_id"].tolist()
                            segments.update(ids)
                            items[item["id"]] = {
                                "scene_id": item["id"], "acquisition_utc": item["properties"]["datetime"],
                                "segment_ids": ids,
                                "item_url": next(link["href"] for link in item["links"] if link["rel"] == "self"),
                            }
                        link = next((link for link in page.get("links", []) if link["rel"] == "next"), None)
                        if link is None:
                            break
                        url, method = link["href"], link.get("method", "GET").upper()
                        body = ({**payload, **link.get("body", {})} if link.get("merge") else link.get("body")) if method == "POST" else None
                    else:
                        raise ValueError("catalogue pagination limit exceeded")
                    result["status"] = "catalogue_complete"
                except (requests.RequestException, KeyError, ValueError) as exc:
                    result.update(status="failed", error_type=type(exc).__name__)
                result.update(scene_count=len(items), segments_with_catalogue_scenes=len(segments))
                write_json(path, {"query": payload, "summary": result, "scenes": list(items.values())})
                summary.append(result)
    fields = ["corridor_id", "quarter", "segments", "status", "scene_count", "segments_with_catalogue_scenes", "error_type"]
    write_csv(output / "coverage.csv", summary, fields)
    return {"complete": sum(row["status"] == "catalogue_complete" for row in summary), "batches": len(summary)}


def inventory_pilot_scenes(config: dict[str, Any], root: Path) -> dict[str, Any]:
    geometry_path = root / "data/processed/geometry.gpkg"
    if not geometry_path.exists():
        raise FileNotFoundError("run import-roads before satellite-inventory")
    corridor = config["pilot"]["corridor_id"]
    buffers = gpd.read_file(geometry_path, layer="buffers_200m").to_crs("EPSG:4326")
    selected = buffers[buffers.corridor_id == corridor]
    if selected.empty:
        raise ValueError(f"pilot corridor {corridor} has no derived buffers")
    # Start with the first approved part/segment to keep metadata and transfer scope bounded.
    aoi = selected.iloc[[0]].union_all()
    request = {
        "collections": [config["sources"]["sentinel_collection"]],
        "intersects": mapping(aoi),
        "datetime": f"{config['pilot']['start']}T00:00:00Z/{config['pilot']['end']}T23:59:59Z",
        "query": {"eo:cloud_cover": {"lte": config["pilot"]["max_cloud_percent"]}},
        "limit": 100,
    }
    endpoint = config["sources"]["sentinel_stac"].rstrip("/") + "/search"
    response = requests.post(endpoint, json=request, timeout=60)
    response.raise_for_status()
    payload = response.json()
    rows = []
    for item in payload.get("features", []):
        props = item.get("properties", {})
        assets = item.get("assets", {})
        rows.append({
            "corridor_id": corridor,
            "segment_id": selected.iloc[0].segment_id,
            "scene_id": item.get("id"),
            "acquisition_utc": props.get("datetime") or props.get("start_datetime"),
            "cloud_cover_percent": props.get("eo:cloud_cover"),
            "platform": props.get("platform"),
            "processing_level": props.get("processing:level"),
            "tile_id": props.get("grid:code") or props.get("s2:mgrs_tile"),
            "asset_keys": ",".join(sorted(assets)),
            "item_url": next((link.get("href") for link in item.get("links", []) if link.get("rel") == "self"), None),
        })
    rows.sort(key=lambda row: (row["acquisition_utc"] or "", row["scene_id"] or ""))
    output = root / config["paths"]["outputs"] / "satellite"
    write_json(output / "pilot_stac_request.json", {"endpoint": endpoint, "request": request})
    write_csv(output / "pilot_scene_inventory.csv", rows, ["corridor_id", "segment_id", "scene_id", "acquisition_utc", "cloud_cover_percent", "platform", "processing_level", "tile_id", "asset_keys", "item_url"])
    # Concrete review packet: lowest catalogue cloud-cover scene in each pilot quarter.
    by_quarter: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        timestamp = row["acquisition_utc"] or ""
        if len(timestamp) >= 7:
            month = int(timestamp[5:7])
            quarter = f"{timestamp[:4]}Q{(month - 1) // 3 + 1}"
            by_quarter.setdefault(quarter, []).append(row)
    packet = []
    for quarter, candidates in sorted(by_quarter.items()):
        chosen = min(candidates, key=lambda row: float(row["cloud_cover_percent"] if row["cloud_cover_percent"] is not None else 101))
        packet.append({
            "sample_id": f"{chosen['segment_id']}:{quarter}", "sample_group": chosen["segment_id"],
            "split": "development_pending_assignment", "corridor_id": corridor, "segment_id": chosen["segment_id"],
            "quarter": quarter, "scene_id": chosen["scene_id"], "acquisition_utc": chosen["acquisition_utc"],
            "catalogue_cloud_cover_percent": chosen["cloud_cover_percent"], "reference_source": "pending_human_reference",
            "reference_acquisition_date": "", "spatial_resolution_m": "", "label": "", "confidence": "", "annotator": "", "notes": "",
        })
    annotations = root / config["paths"]["annotations"] / "review_packets"
    write_csv(annotations / "pilot_reference_review_packet.csv", packet, ["sample_id", "sample_group", "split", "corridor_id", "segment_id", "quarter", "scene_id", "acquisition_utc", "catalogue_cloud_cover_percent", "reference_source", "reference_acquisition_date", "spatial_resolution_m", "label", "confidence", "annotator", "notes"])
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(), "status": "metadata_inventory_complete",
        "provider": "Copernicus Data Space Ecosystem STAC", "collection": config["sources"]["sentinel_collection"],
        "corridor_id": corridor, "segment_id": selected.iloc[0].segment_id, "scene_count": len(rows), "review_packet_rows": len(packet),
        "imagery_download_status": "blocked_missing_copernicus_credentials",
        "required_action": "Configure a Copernicus Data Space account/token or approved public-band provider before pixel transfer.",
    }
    write_json(output / "pilot_scene_report.json", report)
    return report

