"""Resumable acquisition and quarterly coverage for the configured weather archive."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .io import read_csv, sha256, write_csv, write_json
from .quarters import next_quarter
from .weather import VARIABLES, WeatherValidationError, _grid, aggregate_weather, validate_netcdf_payload


def run_weather_archive(config: dict, root: Path, *, limit: int = 0, snapshot: bool = False) -> dict:
    output = root / config["paths"]["outputs"] / "weather"
    raw = root / config["paths"]["weather"] / "archive"
    raw.mkdir(parents=True, exist_ok=True)
    segments = read_csv(output / "segment_grid_lookup.csv")
    corridors = {item["id"] for item in config["corridors"]}
    segments = [row for row in segments if row["corridor_id"] in corridors]
    def cell(row):
        return float(row["expected_grid_latitude"]), float(row["expected_grid_longitude"])

    dataset = config["sources"]["weather_dataset"]
    start, end = (config["archive"][key] for key in ("start", "end"))
    periods = pd.period_range(start, end, freq="Q")
    pilot = {}
    pilot_report = output / "retrieval_report.json"
    if pilot_report.exists():
        for audit in json.loads(pilot_report.read_text())["audits"]:
            if audit["valid"] and audit["dataset"] == dataset:
                location = audit["request"]["location"]
                pilot[(location["latitude"], location["longitude"])] = audit
    client = None
    attempts = 0
    batches, features = [], {}
    for point in sorted({cell(row) for row in segments}):
        lat, lon = point
        cached = pilot.get(point)
        spans = [(start, end, None)]
        if cached:
            first, last = cached["request"]["date"].split("/")
            if start <= first <= last <= end:
                spans = [
                    (start, str((pd.Timestamp(first) - pd.Timedelta(days=1)).date()), None),
                    (first, last, cached),
                    (str((pd.Timestamp(last) + pd.Timedelta(days=1)).date()), end, None),
                ]
        for first, last, reuse in spans:
            if first > last:
                continue
            path = root / reuse["artifact"] if reuse else raw / f"{lat:.1f}_{lon:.1f}_{first}_{last}.zip"
            request = {"variable": VARIABLES, "location": {"latitude": lat, "longitude": lon},
                       "date": f"{first}/{last}", "data_format": "netcdf"}
            batch = {"artifact": str(path.relative_to(root)), "dataset": dataset, "request": request}
            batches.append(batch)
            try:
                if not path.exists():
                    partial = path.with_suffix(".download")
                    if not snapshot and limit == 0 and partial.is_file():
                        batch["rejected_artifact"] = str(partial.relative_to(root))
                        batch["rejected_sha256"] = sha256(partial)
                        validate_netcdf_payload(partial, start=first, end=last, latitude=lat, longitude=lon)
                    if reuse or attempts >= limit:
                        batch["status"] = "missing"
                        continue
                    attempts += 1
                    if client is None:
                        import cdsapi
                        client = cdsapi.Client(quiet=True, retry_max=2, timeout=60)
                    partial = path.with_suffix(".download")
                    client.retrieve(dataset, request, str(partial))
                    validate_netcdf_payload(partial, start=first, end=last, latitude=lat, longitude=lon)
                    partial.replace(path)
                digest = sha256(path)
                if reuse and digest != reuse["sha256"]:
                    raise ValueError("pilot checksum mismatch")
                audit, frame = validate_netcdf_payload(path, start=first, end=last, latitude=lat, longitude=lon)
                coords = audit["returned_coordinates"]
                verified = tuple(_grid(coords[key][0]) for key in ("latitude", "longitude"))
                if verified != point or audit["variables"]["tp"]["units"] != "m":
                    raise ValueError("unexpected verified cell or precipitation units")
                quarter_features = {}
                for (year, quarter), hours in frame.groupby([frame.time.dt.year, frame.time.dt.quarter]):
                    period = pd.Period(year=int(year), quarter=int(quarter), freq="Q")
                    lower = period.start_time.tz_localize("UTC")
                    upper = (period + 1).start_time.tz_localize("UTC")
                    if hours.time.iloc[0] != lower or hours.time.iloc[-1] != upper - pd.Timedelta(hours=1):
                        continue
                    key = (verified, period)
                    if key in features:
                        raise ValueError("duplicate verified cell-quarter")
                    issue = str(period)
                    quarter_features[key] = {
                        "issue_quarter": issue, "target_quarter": next_quarter(issue),
                        "feature_cutoff_utc": (upper - pd.Timedelta(seconds=1)).isoformat(),
                        "latest_observation_utc": hours.time.iloc[-1].isoformat(),
                        "hour_count": len(hours), "returned_grid_latitude": coords["latitude"][0],
                        "returned_grid_longitude": coords["longitude"][0],
                        "artifact": batch["artifact"], "sha256": digest, **aggregate_weather(hours),
                    }
                features.update(quarter_features)
                batch.update(status="validated", sha256=digest, hour_count=audit["hour_count"])
            except WeatherValidationError as exc:
                batch.update(status="failed", error_type=type(exc).__name__, validation_errors=exc.errors,
                             returned_coordinates=exc.audit["returned_coordinates"],
                             missing_or_non_finite_value_count=exc.audit["missing_or_non_finite_value_count"])
            except Exception as exc:
                batch.update(status="failed", error_type=type(exc).__name__)
    rows = []
    coverage = []
    quarters = []
    for corridor in sorted(corridors):
        members = [row for row in segments if row["corridor_id"] == corridor]
        counts = dict(complete=0, partial=0, missing=0)
        for period in periods:
            available = 0
            for row in members:
                values = features.get((cell(row), period))
                if values:
                    available += 1
                    rows.append({**{key: row[key] for key in ("corridor_id", "segment_id", "grid_cell_id")}, **values})
            status = "missing" if not available else "complete" if available == len(members) else "partial"
            counts[status] += 1
            quarters.append({"corridor_id": corridor, "quarter": str(period), "status": status,
                             "validated_segments": available, "expected_segments": len(members)})
        coverage.append({"corridor_id": corridor, "segments": len(members), **counts})
    destination = output / "snapshot" if snapshot else output
    write_csv(destination / "archive_coverage.csv", coverage, list(coverage[0]))
    write_csv(destination / "archive_quarter_coverage.csv", quarters, list(quarters[0]))
    if rows:
        feature_path = destination / "weather_archive.csv" if snapshot else root / "data/processed/weather_archive.csv"
        write_csv(feature_path, rows, list(rows[0]))
    result = {"row_count": len(rows), "coverage": coverage, "batches": batches,
              "availability_assumption": config["forecast"]["retrospective_availability_assumption"]}
    write_json(destination / "archive_report.json", result)
    return result
