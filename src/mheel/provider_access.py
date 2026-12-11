from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from .io import sha256, write_json
from .weather import WeatherValidationError, validate_netcdf_payload


def _configured_cds() -> bool:
    return bool(os.environ.get("CDSAPI_KEY") or (Path.home() / ".cdsapirc").is_file())


def _configured_cdse() -> bool:
    return bool(
        os.environ.get("AWS_ACCESS_KEY_ID")
        and os.environ.get("AWS_SECRET_ACCESS_KEY")
    ) or (Path.home() / ".aws/credentials").is_file()


def check_cds(config: dict[str, Any], root: Path) -> dict[str, Any]:
    output = root / config["paths"]["outputs"] / "access"
    result: dict[str, Any] = {
        "provider": "Copernicus Climate Data Store",
        "dataset": config["sources"]["weather_dataset"],
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "credentials_present": _configured_cds(),
        "sample_scope": "pilot cell 25.9N, 49.7E; 2024-01-01; five required variables",
    }
    if not _configured_cds():
        result.update({
            "status": "blocked_missing_credentials",
            "retrieval_attempted": False,
            "required_action": "Log into CDS, accept the reanalysis-era5-land-timeseries terms, then configure CDSAPI_KEY or ~/.cdsapirc.",
        })
        write_json(output / "cds.json", result)
        return result

    import cdsapi

    request = {
        "variable": ["10m_u_component_of_wind", "10m_v_component_of_wind", "2m_temperature", "2m_dewpoint_temperature", "total_precipitation"],
        "location": {"latitude": 25.9, "longitude": 49.7},
        "date": "2024-01-01/2024-01-01",
        "data_format": "netcdf",
    }
    target = root / config["paths"]["weather"] / "access_check" / "era5land_20240101_25.9_49.7.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    request_submitted = not target.exists()
    try:
        if request_submitted:
            cdsapi.Client().retrieve(config["sources"]["weather_dataset"], request, str(target))
        audit, _ = validate_netcdf_payload(
            target, start="2024-01-01", end="2024-01-01", latitude=25.9, longitude=49.7
        )
        result.update({"status": "sample_verified", "retrieval_attempted": request_submitted, "existing_artifact_reused": not request_submitted, "request": request, "artifact": str(target.relative_to(root)), "sha256": sha256(target), **audit})
    except WeatherValidationError as exc:
        result.update({"status": "sample_validation_failed", "retrieval_attempted": request_submitted, "existing_artifact_reused": not request_submitted, "request": request, "artifact": str(target.relative_to(root)), "sha256": sha256(target), **exc.audit})
    except Exception as exc:
        result.update({"status": "retrieval_failed", "retrieval_attempted": request_submitted, "existing_artifact_reused": not request_submitted, "error_type": type(exc).__name__, "error_summary": _safe_error(exc)})
    write_json(output / "cds.json", result)
    return result


def check_cdse_s3(config: dict[str, Any], root: Path) -> dict[str, Any]:
    output = root / config["paths"]["outputs"] / "access"
    result: dict[str, Any] = {
        "provider": "Copernicus Data Space Ecosystem S3",
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "credentials_present": _configured_cdse(),
        "sample_scope": "first 1024 bytes of B04, B08, B11 and SCL for the selected Q1 pilot scene",
    }
    if not _configured_cdse():
        result.update({"status": "blocked_missing_credentials", "retrieval_attempted": False, "required_action": "Generate CDSE S3 access/secret keys and configure standard AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY or ~/.aws/credentials."})
        write_json(output / "cdse_s3.json", result)
        return result
    inventory = root / config["paths"]["outputs"] / "satellite" / "pilot_scene_inventory.csv"
    if not inventory.exists():
        result.update({"status": "blocked_missing_scene_inventory", "retrieval_attempted": False})
        write_json(output / "cdse_s3.json", result)
        return result
    with inventory.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    chosen = min((row for row in rows if row["acquisition_utc"].startswith("2024-01")), key=lambda row: float(row["cloud_cover_percent"] or 101))
    item = requests.get(chosen["item_url"], timeout=30).json()
    assets = {key: item["assets"][key]["href"] for key in ("B04_10m", "B08_10m", "B11_20m", "SCL_20m")}
    result.update({"scene_id": chosen["scene_id"], "assets": {key: href.replace("s3://eodata/", "eodata/") for key, href in assets.items()}})
    import boto3

    try:
        client = boto3.client("s3", endpoint_url="https://eodata.dataspace.copernicus.eu", region_name="default")
        checks = {}
        for key, href in assets.items():
            object_key = href.removeprefix("s3://eodata/")
            response = client.get_object(Bucket="eodata", Key=object_key, Range="bytes=0-1023")
            content = response["Body"].read()
            checks[key] = {"bytes_received": len(content), "content_length": response.get("ContentLength"), "etag": response.get("ETag")}
        result.update({"status": "sample_verified", "retrieval_attempted": True, "range_checks": checks})
    except Exception as exc:
        result.update({"status": "retrieval_failed", "retrieval_attempted": True, "error_type": type(exc).__name__, "error_summary": _safe_error(exc)})
    write_json(output / "cdse_s3.json", result)
    return result


def check_cdse(config: dict[str, Any], root: Path) -> dict[str, Any]:
    if config.get("sources", {}).get("cdse_backend", "s3") == "s3":
        return check_cdse_s3(config, root)
    from .cdse_odata import OData, credentials

    outputs = root / config["paths"]["outputs"]
    result = {"backend": "odata", "checked_utc": datetime.now(timezone.utc).isoformat(),
              "status": "blocked_missing_credentials", "retrieval_attempted": False}
    result["prior_manual_evidence"] = {
        "source": "operator report",
        "odata_oauth_http_status": 200,
        "odata_product_uuid": "4365b9f6-704e-4a07-a755-e94b505e021e",
        "odata_assets_with_verified_1024_byte_jp2_range": ["B04_10m", "B08_10m", "B11_20m", "SCL_20m"],
        "s3_reported_errors": ["SignatureDoesNotMatch", "InvalidAccessKeyId"],
    }
    try:
        login = credentials()
        if login:
            result["retrieval_attempted"] = True
            client = OData(login)
            with (outputs / "satellite/pilot_scene_inventory.csv").open(newline="") as handle:
                scene = next(row for row in csv.DictReader(handle)
                             if row["scene_id"] == "S2B_MSIL2A_20240102T072319_N0510_R006_T39RUJ_20240102T085803")
            name = scene["scene_id"] + ".SAFE"
            product = client.resolve(name)
            item = requests.get(scene["item_url"], timeout=30)
            item.raise_for_status()
            assets = item.json()["assets"]
            result.update(product=name, product_uuid=product, range_checks={})
            for band in ("B04_10m", "B08_10m", "B11_20m", "SCL_20m"):
                result["range_checks"][band] = client.probe(client.url(product, name, assets[band]["href"]))
            result["status"] = "sample_verified"
    except Exception as exc:
        result.update(status="retrieval_failed", error_type=type(exc).__name__)
    write_json(outputs / "access/cdse.json", result)
    return result


def _safe_error(exc: Exception) -> str:
    text = " ".join(str(exc).split())
    for marker in ("key=", "token=", "Authorization"):
        if marker.lower() in text.lower():
            return f"{type(exc).__name__}; details redacted because they may contain credential material"
    return text[:500]

