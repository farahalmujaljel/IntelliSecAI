from __future__ import annotations

import json
import os
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

from .io import write_csv, write_json

VARIABLES = [
    "10m_u_component_of_wind", "10m_v_component_of_wind", "2m_temperature",
    "2m_dewpoint_temperature", "total_precipitation",
]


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
    client = cdsapi.Client()
    retrieved = []
    for index, spec in enumerate(requests, 1):
        target = target_dir / f"era5land_pilot_cell_{index:03d}.zip"
        if not target.exists():
            client.retrieve(spec["dataset"], spec["request"], str(target))
        retrieved.append(str(target.relative_to(root)))
    report = {"status": "retrieved_pending_response_audit", "files": retrieved}
    write_json(root / config["paths"]["outputs"] / "weather" / "retrieval_report.json", report)
    return report


def audit_hourly(frame: pd.DataFrame, time_column: str = "time") -> dict[str, Any]:
    times = pd.to_datetime(frame[time_column], utc=True)
    duplicates = int(times.duplicated().sum())
    ordered = times.drop_duplicates().sort_values()
    expected = pd.date_range(ordered.min(), ordered.max(), freq="h", tz="UTC") if len(ordered) else []
    missing = len(expected) - len(ordered)
    return {"row_count": len(frame), "duplicate_hours": duplicates, "missing_hours_within_bounds": int(missing), "start_utc": None if not len(ordered) else ordered.iloc[0].isoformat(), "end_utc": None if not len(ordered) else ordered.iloc[-1].isoformat()}


def aggregate_weather(frame: pd.DataFrame) -> dict[str, float]:
    required = {"u10", "v10", "t2m", "d2m", "tp"}
    missing = required - set(frame)
    if missing:
        raise ValueError(f"missing weather variables: {sorted(missing)}")
    wind = np.hypot(frame.u10, frame.v10)
    temperature_c = frame.t2m - 273.15
    dewpoint_c = frame.d2m - 273.15
    # Magnus approximation; inputs originate in kelvin but are converted to Celsius here.
    rh = 100 * np.exp((17.625 * dewpoint_c) / (243.04 + dewpoint_c) - (17.625 * temperature_c) / (243.04 + temperature_c))
    return {
        "weather_wind_mean_ms": float(wind.mean()), "weather_wind_max_ms": float(wind.max()),
        "weather_temperature_mean_k": float(frame.t2m.mean()), "weather_dewpoint_mean_k": float(frame.d2m.mean()),
        "weather_rainfall_sum_m": float(frame.tp.sum()), "weather_relative_humidity_mean": float(np.clip(rh, 0, 100).mean()),
    }

