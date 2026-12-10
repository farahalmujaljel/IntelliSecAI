from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import requests
from shapely.geometry import mapping

from .io import write_csv, write_json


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

