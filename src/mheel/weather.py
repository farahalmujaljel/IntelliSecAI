from __future__ import annotations

import json
import os
import tempfile
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any
from zipfile import ZipFile, is_zipfile

import geopandas as gpd
import numpy as np
import pandas as pd

from .io import read_csv, sha256, write_csv, write_json
from .quarters import next_quarter

VARIABLES = [
    "10m_u_component_of_wind", "10m_v_component_of_wind", "2m_temperature",
    "2m_dewpoint_temperature", "total_precipitation",
]

NETCDF_VARIABLES = {
    "10m_u_component_of_wind": "u10",
    "10m_v_component_of_wind": "v10",
    "2m_temperature": "t2m",
    "2m_dewpoint_temperature": "d2m",
    "total_precipitation": "tp",
}
REQUIRED_NETCDF_VARIABLES = tuple(NETCDF_VARIABLES.values())


class WeatherValidationError(ValueError):
    """Raised when a provider payload fails the non-destructive weather gate."""

    def __init__(self, errors: list[str], audit: dict[str, Any]):
        super().__init__("; ".join(errors))
        self.errors = errors
        self.audit = audit


def _expected_hours(start: str | date, end: str | date) -> pd.DatetimeIndex:
    start_day = pd.Timestamp(start, tz="UTC").normalize()
    end_day = pd.Timestamp(end, tz="UTC").normalize()
    return pd.date_range(start_day, end_day + timedelta(hours=23), freq="h")


def validate_netcdf_payload(
    path: Path,
    *,
    start: str | date,
    end: str | date,
    latitude: float,
    longitude: float,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Validate and normalize a point time-series payload without filling/dropping data."""
    import xarray as xr

    members: list[tuple[str, bytes | None]] = []
    if is_zipfile(path):
        with ZipFile(path) as archive:
            members = [(name, archive.read(name)) for name in archive.namelist() if name.endswith((".nc", ".netcdf"))]
    else:
        members = [(path.name, None)]

    errors: list[str] = []
    if not members:
        errors.append("payload contains no NetCDF members")
    variables: dict[str, Any] = {}
    coordinates: dict[str, list[float]] = {}
    series: dict[str, pd.Series] = {}
    source_time_coordinates: dict[str, str] = {}
    variable_members: dict[str, str] = {}

    for name, content in members:
        temporary: Path | None = None
        if content is None:
            dataset_path = path
        else:
            handle = tempfile.NamedTemporaryFile(suffix=".nc", delete=False)
            handle.write(content)
            handle.close()
            dataset_path = Path(handle.name)
            temporary = dataset_path
        try:
            with xr.open_dataset(dataset_path) as dataset:
                time_names = [candidate for candidate in ("time", "valid_time") if candidate in dataset.coords]
                if len(time_names) != 1:
                    errors.append(f"{name}: expected exactly one time or valid_time coordinate")
                    continue
                time_name = time_names[0]
                source_time_coordinates[name] = time_name
                raw_times = np.asarray(dataset[time_name].values).reshape(-1)
                times = pd.DatetimeIndex(pd.to_datetime(raw_times, utc=True))
                if len(times) == 0:
                    errors.append(f"{name}: temporal dimension is empty")
                if times.duplicated().any():
                    errors.append(f"{name}: duplicate timestamps")

                for coordinate, expected_value in (("latitude", latitude), ("longitude", longitude)):
                    if coordinate not in dataset.coords:
                        errors.append(f"{name}: missing {coordinate} coordinate")
                        continue
                    values = np.asarray(dataset[coordinate].values, dtype=float).reshape(-1)
                    coordinates.setdefault(coordinate, [float(value) for value in values])
                    if len(values) != 1 or not np.isfinite(values).all() or not np.allclose(values, expected_value, atol=1e-6, rtol=0):
                        errors.append(f"{name}: {coordinate} does not match requested point {expected_value}")

                for variable in dataset.data_vars:
                    data = dataset[variable]
                    variables[variable] = {"units": data.attrs.get("units"), "long_name": data.attrs.get("long_name")}
                    if variable not in REQUIRED_NETCDF_VARIABLES:
                        continue
                    if variable in series:
                        errors.append(f"{variable}: appears in multiple NetCDF members")
                        continue
                    if time_name not in data.dims:
                        errors.append(f"{name}: {variable} is not indexed by {time_name}")
                        continue
                    non_time_size = int(data.size / max(len(times), 1))
                    if non_time_size != 1 or data.sizes[time_name] != len(times):
                        errors.append(f"{name}: {variable} is not a single-point hourly series")
                        continue
                    values = np.asarray(data.values).reshape(-1)
                    if len(values) != len(times):
                        errors.append(f"{name}: {variable} timestamp/value counts differ")
                        continue
                    if not np.isfinite(values).all():
                        errors.append(f"{name}: {variable} contains missing or non-finite values")
                    series[variable] = pd.Series(values, index=times, name=variable)
                    variable_members[variable] = name
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    missing_variables = sorted(set(REQUIRED_NETCDF_VARIABLES) - set(series))
    if missing_variables:
        errors.append(f"missing required variables: {missing_variables}")

    expected = _expected_hours(start, end)
    reference: pd.DatetimeIndex | None = None
    for variable, values in series.items():
        times = pd.DatetimeIndex(values.index)
        if reference is None:
            reference = times
        elif not times.equals(reference):
            errors.append(f"{variable}: timestamps are not aligned with the other required variables")
        if not times.equals(expected):
            missing = expected.difference(times)
            outside = times.difference(expected)
            if len(missing):
                errors.append(f"{variable}: missing {len(missing)} expected hourly timestamps")
            if len(outside):
                errors.append(f"{variable}: contains {len(outside)} timestamps outside requested period")
            if not len(missing) and not len(outside):
                errors.append(f"{variable}: timestamps are not in consecutive chronological order")

    frame = pd.DataFrame({name: values for name, values in series.items()}) if series else pd.DataFrame()
    if reference is not None:
        frame.index.name = "time"
    audit = {
        "valid": not errors,
        "validation_errors": errors,
        "netcdf_members": [name for name, _ in members],
        "source_time_coordinates": source_time_coordinates,
        "returned_coordinates": coordinates,
        "variables": variables,
        "variable_members": variable_members,
        "hour_count": 0 if reference is None else len(reference),
        "expected_hour_count": len(expected),
        "first_time": None if reference is None or not len(reference) else reference[0].isoformat(),
        "last_time": None if reference is None or not len(reference) else reference[-1].isoformat(),
        "timestamps_unique": reference is not None and not reference.duplicated().any(),
        "timestamps_continuous": reference is not None and reference.equals(expected),
        "variables_temporally_aligned": bool(series) and all(pd.DatetimeIndex(item.index).equals(reference) for item in series.values()),
        "missing_or_non_finite_value_count": int(sum((~np.isfinite(item.to_numpy())).sum() for item in series.values())),
        "weather_value_count": int(sum(len(item) for item in series.values())),
    }
    if errors:
        raise WeatherValidationError(errors, audit)
    return audit, frame.reset_index()


def _grid(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def plan_weather_requests(config: dict[str, Any], root: Path) -> dict[str, Any]:
    geometry_path = root / "data/processed/geometry.gpkg"
    if not geometry_path.exists():
        raise FileNotFoundError("run import-roads before weather-plan")
    points = gpd.read_file(geometry_path, layer="weather_request_points").to_crs("EPSG:4326")
    lookup = []
    cells: dict[tuple[float, float], list[str]] = defaultdict(list)
    for row in points.itertuples():
        expected_lon, expected_lat = _grid(row.geometry.x), _grid(row.geometry.y)
        cell_id = f"era5land_{expected_lat:+05.1f}_{expected_lon:+06.1f}".replace("+", "p").replace("-", "m")
        cells[(expected_lat, expected_lon)].append(row.segment_id)
        lookup.append({
            "corridor_id": row.corridor_id, "segment_id": row.segment_id,
            "requested_latitude": row.geometry.y, "requested_longitude": row.geometry.x,
            "expected_grid_latitude": expected_lat, "expected_grid_longitude": expected_lon,
            "returned_grid_latitude": "", "returned_grid_longitude": "", "grid_cell_id": cell_id,
            "coordinate_status": "expected_only_pending_actual_response",
        })
    output = root / config["paths"]["outputs"] / "weather"
    write_csv(output / "segment_grid_lookup.csv", lookup, ["corridor_id", "segment_id", "requested_latitude", "requested_longitude", "expected_grid_latitude", "expected_grid_longitude", "returned_grid_latitude", "returned_grid_longitude", "grid_cell_id", "coordinate_status"])
    requests = []
    pilot_corridor = config["pilot"]["corridor_id"]
    pilot_cells = {(r["expected_grid_latitude"], r["expected_grid_longitude"]) for r in lookup if r["corridor_id"] == pilot_corridor}
    for latitude, longitude in sorted(pilot_cells):
        request = {
            "variable": VARIABLES,
            "location": {"latitude": latitude, "longitude": longitude},
            "date": f"{config['pilot']['start']}/{config['pilot']['end']}",
            "data_format": "netcdf",
        }
        requests.append({"dataset": config["sources"]["weather_dataset"], "request": request})
    write_json(output / "pilot_requests.json", requests)
    report = {
        "dataset": config["sources"]["weather_dataset"], "segment_count": len(lookup),
        "unique_expected_grid_cells": len(cells), "pilot_request_count": len(requests),
        "credentials_configured": bool(os.environ.get("CDSAPI_KEY") or (Path.home() / ".cdsapirc").exists()),
        "retrieval_status": "ready" if (os.environ.get("CDSAPI_KEY") or (Path.home() / ".cdsapirc").exists()) else "blocked_missing_cds_personal_access_token_and_terms_acceptance",
        "precipitation_semantics": "The time-series product documentation states accumulation variables are de-accumulated to hourly resolution; actual response metadata must still be retained and checked.",
        "units_expected": {"10m_u_component_of_wind": "m s-1", "10m_v_component_of_wind": "m s-1", "2m_temperature": "K", "2m_dewpoint_temperature": "K", "total_precipitation": "m"},
    }
    write_json(output / "request_plan_report.json", report)
    return report


def retrieve_weather_pilot(config: dict[str, Any], root: Path) -> dict[str, Any]:
    import cdsapi

    request_path = root / config["paths"]["outputs"] / "weather" / "pilot_requests.json"
    if not request_path.exists():
        raise FileNotFoundError("run weather-plan first")
    if not (os.environ.get("CDSAPI_KEY") or (Path.home() / ".cdsapirc").exists()):
        raise PermissionError("CDS access requires login, dataset terms acceptance, and a token in CDSAPI_KEY or ~/.cdsapirc")
    requests = json.loads(request_path.read_text(encoding="utf-8"))
    target_dir = root / config["paths"]["weather"] / "pilot"
    target_dir.mkdir(parents=True, exist_ok=True)
    client = None
    retrieved = []
    audits = []
    for index, spec in enumerate(requests, 1):
        target = target_dir / f"era5land_pilot_cell_{index:03d}.zip"
        if not target.exists():
            if client is None:
                client = cdsapi.Client()
            client.retrieve(spec["dataset"], spec["request"], str(target))
        request = spec["request"]
        start, end = request["date"].split("/", 1)
        audit, _ = validate_netcdf_payload(
            target,
            start=start,
            end=end,
            latitude=float(request["location"]["latitude"]),
            longitude=float(request["location"]["longitude"]),
        )
        retrieved.append(str(target.relative_to(root)))
        audits.append({
            "artifact": str(target.relative_to(root)),
            "sha256": sha256(target),
            "dataset": spec["dataset"],
            "request": request,
            **audit,
        })
    report = {"status": "retrieved_and_validated", "files": retrieved, "audits": audits}
    write_json(root / config["paths"]["outputs"] / "weather" / "retrieval_report.json", report)
    return report


def aggregate_weather_pilot(config: dict[str, Any], root: Path) -> int:
    output = root / config["paths"]["outputs"] / "weather"
    report = json.loads((output / "retrieval_report.json").read_text())
    pilot = config["pilot"]
    start, end = pilot["start"], pilot["end"]
    segments = [row for row in read_csv(output / "segment_grid_lookup.csv")
                if row["corridor_id"] == pilot["corridor_id"]]
    if not segments or len({row["segment_id"] for row in segments}) != len(segments):
        raise ValueError("pilot segment lookup is empty or contains duplicate segments")
    if report["status"] != "retrieved_and_validated":
        raise ValueError("pilot retrieval must pass validation first")
    cells = {}
    for entry in report["audits"]:
        request = entry["request"]
        if entry["dataset"] != config["sources"]["weather_dataset"] or request["date"] != f"{start}/{end}":
            raise ValueError("pilot audit does not match configured dataset and period")
        path = root / entry["artifact"]
        if sha256(path) != entry["sha256"]:
            raise ValueError(f"pilot artifact checksum mismatch: {path.name}")
        audit, frame = validate_netcdf_payload(path, start=start, end=end, **request["location"])
        if audit["variables"]["tp"]["units"] != "m":
            raise ValueError("expected hourly precipitation depth in metres")
        coordinates = audit["returned_coordinates"]
        lat, lon = coordinates["latitude"][0], coordinates["longitude"][0]
        key = (_grid(lat), _grid(lon))
        if key in cells:
            raise ValueError(f"duplicate verified pilot cell: {key}")
        features = []
        for (year, quarter), hours in frame.groupby([frame.time.dt.year, frame.time.dt.quarter]):
            issue = f"{year}Q{quarter}"
            boundary = pd.Timestamp(year=int(year), month=3 * int(quarter) - 2, day=1, tz="UTC") + pd.DateOffset(months=3)
            cutoff = boundary - timedelta(seconds=1)
            features.append({
                "issue_quarter": issue, "target_quarter": next_quarter(issue),
                "feature_cutoff_utc": cutoff.isoformat(),
                "latest_observation_utc": hours.time.iloc[-1].isoformat(),
                "hour_count": len(hours), "returned_grid_latitude": lat,
                "returned_grid_longitude": lon, "artifact": entry["artifact"],
                "sha256": entry["sha256"], **aggregate_weather(hours),
            })
        cells[key] = features
    def expected_cell(row: dict[str, str]) -> tuple[float, float]:
        return float(row["expected_grid_latitude"]), float(row["expected_grid_longitude"])

    if set(cells) != {expected_cell(row) for row in segments}:
        raise ValueError("verified cells do not match the pilot segment lookup")
    rows = [
        {**{key: row[key] for key in ("corridor_id", "segment_id", "grid_cell_id")}, **features}
        for row in sorted(segments, key=lambda item: item["segment_id"])
        for features in cells[expected_cell(row)]
    ]
    write_csv(root / "data/processed/weather.csv", rows, list(rows[0]))
    return len(rows)


def audit_hourly(frame: pd.DataFrame, time_column: str = "time") -> dict[str, Any]:
    times = pd.to_datetime(frame[time_column], utc=True)
    duplicates = int(times.duplicated().sum())
    ordered = times.drop_duplicates().sort_values()
    expected = pd.date_range(ordered.min(), ordered.max(), freq="h", tz="UTC") if len(ordered) else []
    missing = len(expected) - len(ordered)
    return {"row_count": len(frame), "duplicate_hours": duplicates, "missing_hours_within_bounds": int(missing), "start_utc": None if not len(ordered) else ordered.iloc[0].isoformat(), "end_utc": None if not len(ordered) else ordered.iloc[-1].isoformat()}


def aggregate_weather(frame: pd.DataFrame) -> dict[str, float | None]:
    required = {"u10", "v10", "t2m", "d2m", "tp"}
    missing = required - set(frame)
    if missing:
        raise ValueError(f"missing weather variables: {sorted(missing)}")
    wind = np.hypot(frame.u10, frame.v10)
    moving = wind > 0
    # Meteorological direction points toward the source of the wind.
    from_east = -frame.u10[moving] / wind[moving]
    from_north = -frame.v10[moving] / wind[moving]
    temperature_c = frame.t2m - 273.15
    dewpoint_c = frame.d2m - 273.15
    # Magnus approximation; inputs originate in kelvin but are converted to Celsius here.
    rh = 100 * np.exp((17.625 * dewpoint_c) / (243.04 + dewpoint_c) - (17.625 * temperature_c) / (243.04 + temperature_c))
    return {
        "weather_wind_mean_ms": float(wind.mean()), "weather_wind_max_ms": float(wind.max()),
        "weather_temperature_mean_k": float(frame.t2m.mean()), "weather_dewpoint_mean_k": float(frame.d2m.mean()),
        "weather_rainfall_sum_m": float(frame.tp.sum()), "weather_relative_humidity_mean": float(np.clip(rh, 0, 100).mean()),
        "weather_u10_mean_ms": float(frame.u10.mean()),
        "weather_v10_mean_ms": float(frame.v10.mean()),
        "weather_wind_from_east_mean": None if not moving.any() else float(from_east.mean()),
        "weather_wind_from_north_mean": None if not moving.any() else float(from_north.mean()),
    }

