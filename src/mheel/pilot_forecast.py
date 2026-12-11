"""Exploratory persistence comparison for the approved pilot segment."""
import json
from datetime import datetime

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask

from .imagery import provisional_sand_rule
from .io import read_csv, sha256, write_csv, write_json
from .panel import quarter_cutoff
from .quarters import parse_quarter
from .targets import sand_cover_percent


def run_pilot_forecast(config, root, *, full_only=False):
    corridor = config["pilot"]["corridor_id"]
    segment = corridor + "-s0001"
    year = config["pilot"]["start"][:4]
    issue, target = year + "Q1", year + "Q2"
    outputs = root / config["paths"]["outputs"]
    satellite = outputs / "satellite"
    geometry_path = root / "data/processed/geometry.gpkg"
    buffers = gpd.read_file(geometry_path, layer="buffers_200m")
    buffer = buffers.loc[buffers.segment_id == segment]
    processed = root / "data/processed"
    weather_path = processed / "weather.csv"
    weather = [row for row in read_csv(weather_path)
               if row["segment_id"] == segment and row["issue_quarter"] == issue]
    if len(weather) != 1 or weather[0]["target_quarter"] != target:
        raise ValueError("expected exactly one matching issue-quarter weather row")
    weather = weather[0]
    if datetime.fromisoformat(weather["latest_observation_utc"]) > quarter_cutoff(issue):
        raise ValueError("weather observation exceeds issue cutoff")
    if sha256(root / weather["artifact"]) != weather["sha256"]:
        raise ValueError("weather archive checksum mismatch")

    results = []
    for quarter in (issue, target):
        name = f"{segment}_{quarter}"
        directory = satellite / "reference_review"
        if not full_only and not (directory / f"{name}.tif").exists() and quarter == target:
            directory = satellite / "exploratory_q2"
        path = directory / f"{name}.tif"
        if not path.exists():
            return None
        coverage = next((row for row in read_csv(directory / "coverage.csv") if row["quarter"] == quarter), None)
        if coverage is None:
            return None
        if full_only and (int(coverage["scenes_expected"]) == 0 or
                          coverage["scenes_validated"] != coverage["scenes_expected"]):
            return None
        audits = json.loads((directory / "scene_audit.json").read_text())
        composite_manifest = directory / f"{name}_sources.json"
        if composite_manifest.exists():
            manifest = json.loads(composite_manifest.read_text())
            if manifest["composite_sha256"] != sha256(path):
                raise ValueError("composite checksum mismatch")
            ids = manifest["scene_ids"]
            sources = [scene for scene in audits if scene["scene_id"] in ids and scene["status"] == "validated"]
        elif quarter == issue and coverage["scenes_validated"] == "1":
            # The original smoke composite was published before per-composite provenance existed.
            first = "S2B_MSIL2A_20240102T072319_N0510_R006_T39RUJ_20240102T085803"
            sources = [scene for scene in audits if scene["scene_id"] == first and scene["status"] == "validated"]
        elif directory.name == "exploratory_q2" and coverage["scenes_validated"] == "1":
            sources = [scene for scene in audits if scene["status"] == "validated"]
        elif int(coverage["scenes_validated"]) == int(coverage["scenes_expected"]):
            quarter_year, quarter_number = parse_quarter(quarter)
            lower_month = 3 * quarter_number - 2
            sources = []
            for scene in audits:
                acquired = datetime.fromisoformat(scene["acquisition_utc"])
                if (scene["status"] == "validated" and acquired.year == quarter_year
                        and lower_month <= acquired.month < lower_month + 3):
                    sources.append(scene)
        else:
            return None
        if len(sources) != int(coverage["scenes_validated"]):
            raise ValueError("composite scene count and provenance disagree")
        for scene in sources:
            for asset in scene["assets"].values():
                if sha256(root / asset["asset"]) != asset["sha256"]:
                    raise ValueError("native imagery checksum mismatch")
        with rasterio.open(path) as raster:
            projected = buffer.to_crs(raster.crs).geometry.iloc[0]
            inside = geometry_mask([projected], out_shape=raster.shape, transform=raster.transform, invert=True)
            bands = raster.read()
            valid = inside & np.isfinite(bands).all(axis=0)
            classes = provisional_sand_rule(*bands, valid)
            pixel_area = abs(raster.transform.a * raster.transform.e)
        metrics = sand_cover_percent(pixel_area * classes["sand"].sum(),
                                     pixel_area * classes["non_sand"].sum(),
                                     pixel_area * (inside & ~valid).sum())
        if metrics["sand_percent"] is None:
            raise ValueError(f"{quarter} has no valid buffer observations")
        if int(inside.sum()) != int(coverage["buffer_pixels"]) or int(valid.sum()) != int(coverage["observed_pixels"]):
            raise ValueError("reopened raster coverage does not match published counts")
        results.append({"quarter": quarter, **metrics, "composite": str(path.relative_to(root)),
                        "sha256": sha256(path), "scenes": sources, "coverage": coverage})
    forecast, comparison = results
    row = {"status": "exploratory_provisional_mapping", "corridor_id": corridor,
           "segment_id": segment, "issue_quarter": issue, "target_quarter": target,
           "persistence_prediction_percent": forecast["sand_percent"],
           "provisional_q2_mapped_percent": comparison["sand_percent"],
           "absolute_difference_pp": abs(forecast["sand_percent"] - comparison["sand_percent"]),
           "q1_valid_coverage": forecast["valid_coverage"], "q2_valid_coverage": comparison["valid_coverage"]}
    run = "abqaiq_persistence_2024_full_composites" if full_only else "abqaiq_persistence_2024"
    output = outputs / "exploratory" / run
    road = next(entry for entry in json.loads((processed / "road_source_provenance.json").read_text())["files"]
                if entry["corridor_id"] == corridor)
    if sha256(root / config["paths"]["roads"] / road["filename"]) != road["sha256"]:
        raise ValueError("road source checksum mismatch")
    write_csv(output / "predictions.csv", [row], list(row))
    write_json(output / "provenance.json", {"quarters": results, "geometry_sha256": sha256(geometry_path),
                                           "road": road, "issue_weather": weather,
                                           "target_version": "provisional_default_rule",
                                           "availability": config["forecast"]["retrospective_availability_assumption"]})
    return row
