from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .io import sha256, write_csv, write_json
from .quarters import quarters


SOURCE_SUFFIXES = {
    "roads": {".kml", ".kmz", ".gpkg", ".geojson", ".shp", ".csv"},
    "satellite": {".tif", ".tiff", ".jp2", ".xml", ".json", ".safe"},
    "weather": {".nc", ".grib", ".grb", ".csv", ".json"},
    "annotations": {".csv", ".geojson", ".gpkg", ".json"},
}


def run_inventory(config: dict[str, Any], root: Path) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    missing: list[str] = []
    for source, suffixes in SOURCE_SUFFIXES.items():
        directory = root / config["paths"][source]
        files = sorted(p for p in directory.rglob("*") if p.is_file()) if directory.exists() else []
        eligible = [p for p in files if p.suffix.lower() in suffixes]
        if not eligible:
            missing.append(source)
        for path in eligible:
            records.append({
                "source": source,
                "path": str(path.relative_to(root)),
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
                "modified_utc": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
            })

    start_year = int(config["archive"]["start"][:4])
    end_year = int(config["archive"]["end"][:4])
    geometry_ready = (root / "data/processed/geometry.gpkg").exists()
    scene_quarters: set[tuple[str, str]] = set()
    scene_inventory = root / config["paths"]["outputs"] / "satellite" / "pilot_scene_inventory.csv"
    if scene_inventory.exists():
        import csv
        with scene_inventory.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                timestamp = row.get("acquisition_utc", "")
                if len(timestamp) >= 7:
                    month = int(timestamp[5:7])
                    scene_quarters.add((row["corridor_id"], f"{timestamp[:4]}Q{(month - 1) // 3 + 1}"))
    matrix = []
    for corridor in config["corridors"]:
        for quarter in quarters(start_year, end_year):
            satellite_status = "metadata_only" if (corridor["id"], quarter) in scene_quarters else "missing"
            matrix.append({
                "corridor_id": corridor["id"], "part_id": "source_centerline", "quarter": quarter,
                "roads_status": "processed_ready" if geometry_ready else "missing", "satellite_status": satellite_status,
                "weather_status": "missing", "annotation_status": "review_packet_only" if (corridor["id"] == config["pilot"]["corridor_id"] and satellite_status == "metadata_only") else "missing",
                "overall_status": "blocked", "reason": "pixel imagery, ERA5 response, and verified labels are required",
            })
    outputs = root / config["paths"]["outputs"] / "inventory"
    write_csv(outputs / "files.csv", records, ["source", "path", "bytes", "sha256", "modified_utc"])
    write_csv(outputs / "corridor_quarter_status.csv", matrix, ["corridor_id", "part_id", "quarter", "roads_status", "satellite_status", "weather_status", "annotation_status", "overall_status", "reason"])
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "status": "blocked_missing_sources" if missing else "sources_present_unverified",
        "missing_source_groups": missing,
        "file_count": len(records),
        "notes": [
            "Presence is not provenance verification.",
            "Road files must be traced to the approved Drive folder.",
            "Weather must identify dataset reanalysis-era5-land-timeseries and cover every UTC hour in 2021–2025.",
        ],
    }
    write_json(outputs / "report.json", report)
    return report

