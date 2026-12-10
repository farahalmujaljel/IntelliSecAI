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
    matrix = [
        {"corridor_id": corridor["id"], "quarter": quarter, "status": "blocked", "reason": "source metadata not indexed"}
        for corridor in config["corridors"] for quarter in quarters(start_year, end_year)
    ]
    outputs = root / config["paths"]["outputs"] / "inventory"
    write_csv(outputs / "files.csv", records, ["source", "path", "bytes", "sha256", "modified_utc"])
    write_csv(outputs / "corridor_quarter_status.csv", matrix, ["corridor_id", "quarter", "status", "reason"])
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

