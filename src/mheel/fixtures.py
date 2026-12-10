from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any

from .io import write_csv, write_json
from .quarters import quarters
from .splits import build_loco_manifests


def create_synthetic_experiment(config: dict[str, Any], root: Path) -> tuple[Path, Path]:
    rng = random.Random(config["seed"])
    rows = []
    target_quarters = quarters(2021, 2025)
    previous: dict[tuple[str, str], list[float]] = {}
    for corridor_index, corridor in enumerate(config["corridors"]):
        for segment_index in range(1, 4):
            segment_id = f"{corridor['id']}-fixture-s{segment_index:02d}"
            history = [25 + corridor_index * 5 + segment_index]
            for index, target_quarter in enumerate(target_quarters):
                year = int(target_quarter[:4]); quarter = int(target_quarter[-1])
                issue_quarter = f"{year - 1}Q4" if quarter == 1 else f"{year}Q{quarter - 1}"
                wind = 4 + 1.2 * math.sin(index / 2) + rng.uniform(-0.3, 0.3)
                rain = max(0, 0.015 * (1 + math.cos(index / 3)) + rng.uniform(-0.003, 0.003))
                season_sin = math.sin(2 * math.pi * quarter / 4)
                season_cos = math.cos(2 * math.pi * quarter / 4)
                current = history[-1]
                target = min(100, max(0, current + 1.7 * wind - 90 * rain + 2 * season_sin + rng.uniform(-1.5, 1.5)))
                rows.append({
                    "data_status": "synthetic_fixture_not_research", "target_version": "synthetic-v1", "corridor_id": corridor["id"], "segment_id": segment_id,
                    "issue_quarter": issue_quarter, "target_quarter": target_quarter, "feature_cutoff_utc": _cutoff(issue_quarter), "latest_observation_utc": _cutoff(issue_quarter),
                    "sand_percent": current, "sand_lag2": history[-2] if len(history) > 1 else current, "target_sand_percent": target,
                    "valid_coverage": 0.95, "season_sin": season_sin, "season_cos": season_cos,
                    "weather_wind_mean_ms": wind, "weather_wind_max_ms": wind + 4, "weather_temperature_mean_k": 300 + 8 * season_cos,
                    "weather_rainfall_sum_m": rain, "weather_relative_humidity_mean": 35 + 10 * season_cos,
                    "provenance_id": f"SYNTHETIC:{corridor['id']}:{segment_id}:{issue_quarter}", "qa_status": "synthetic_fixture",
                })
                history.append(target)
    output = root / config["paths"]["outputs"] / "synthetic" / "fixture"
    panel = output / "panel.csv"
    fields = list(rows[0])
    write_csv(panel, rows, fields)
    manifests = build_loco_manifests([{key: str(value) for key, value in row.items()} for row in rows], config)
    manifest = output / "loco_manifest.csv"
    write_csv(manifest, manifests, ["fold", "held_out_corridor", "corridor_id", "segment_id", "issue_quarter", "target_quarter", "role", "reason"])
    write_json(output / "SYNTHETIC_ONLY.json", {"synthetic": True, "research_use": False, "row_count": len(rows)})
    return panel, manifest


def _cutoff(quarter: str) -> str:
    year, q = int(quarter[:4]), int(quarter[-1])
    month_day = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}[q]
    return f"{year}-{month_day}T23:59:59Z"

