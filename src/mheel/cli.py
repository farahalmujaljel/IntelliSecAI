from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from .inventory import run_inventory
from .geometry import import_roads
from .satellite import inventory_pilot_scenes
from .weather import aggregate_weather_pilot, plan_weather_requests, retrieve_weather_pilot
from .experiments import run_experiments
from .fixtures import create_synthetic_experiment
from .reporting import build_reports
from .provider_access import check_cds, check_cdse
from .weather_archive import run_weather_archive
from .io import load_config, read_csv, write_csv, write_json
from .metrics import regression_metrics
from .models import persistence, seasonal_naive
from .panel import validate_panel
from .splits import build_loco_manifests


def _config(args: argparse.Namespace):
    return load_config(args.config)


def inventory(args: argparse.Namespace) -> int:
    config, root = _config(args)
    report = run_inventory(config, root)
    print(f"inventory: {report['status']} ({report['file_count']} files)")
    return 0


def validate(args: argparse.Namespace) -> int:
    config, root = _config(args)
    path = root / config["paths"]["panel"]
    if not path.exists():
        print(f"blocked: missing canonical panel {path}", file=sys.stderr)
        return 2
    report = validate_panel(read_csv(path))
    write_json(root / config["paths"]["outputs"] / "qa" / "panel_validation.json", report)
    print(f"panel: {'valid' if report['valid'] else 'invalid'} ({report['row_count']} rows)")
    return 0 if report["valid"] else 1


def split(args: argparse.Namespace) -> int:
    config, root = _config(args)
    path = root / config["paths"]["panel"]
    if not path.exists():
        print(f"blocked: missing canonical panel {path}", file=sys.stderr)
        return 2
    rows = read_csv(path)
    validation = validate_panel(rows)
    if not validation["valid"]:
        print("blocked: panel validation failed", file=sys.stderr)
        return 1
    manifests = build_loco_manifests(rows, config)
    fields = ["fold", "held_out_corridor", "corridor_id", "segment_id", "issue_quarter", "target_quarter", "role", "reason"]
    output = root / config["paths"]["outputs"] / "splits"
    write_csv(output / "loco_manifest.csv", manifests, fields)
    counts = Counter((row["fold"], row["role"]) for row in manifests)
    write_json(output / "counts.json", {f"{fold}:{role}": count for (fold, role), count in sorted(counts.items())})
    print(f"split: wrote {len(manifests)} assignments")
    return 0


def evaluate(args: argparse.Namespace) -> int:
    config, root = _config(args)
    panel_path = root / config["paths"]["panel"]
    manifest_path = root / config["paths"]["outputs"] / "splits" / "loco_manifest.csv"
    if not panel_path.exists() or not manifest_path.exists():
        print("blocked: validated panel and split manifest are required", file=sys.stderr)
        return 2
    rows = read_csv(panel_path)
    manifest = read_csv(manifest_path)
    test_keys = {(r["held_out_corridor"], r["corridor_id"], r["segment_id"], r["issue_quarter"]): r["fold"] for r in manifest if r["role"] == "test"}
    seasonal = seasonal_naive(rows)
    predictions = []
    for row, seasonal_prediction in zip(rows, seasonal, strict=True):
        key_base = (row["corridor_id"], row["segment_id"], row["issue_quarter"])
        for held_out in (item["id"] for item in config["corridors"]):
            fold = test_keys.get((held_out, *key_base))
            observed = row.get("target_sand_percent", "")
            if not fold or observed == "":
                continue
            for model, prediction in (("persistence", persistence(row)), ("seasonal_naive", seasonal_prediction)):
                if prediction is not None:
                    predictions.append({"fold": fold, "corridor_id": row["corridor_id"], "segment_id": row["segment_id"], "issue_quarter": row["issue_quarter"], "target_quarter": row["target_quarter"], "observed": observed, "model": model, "prediction": prediction, "error": prediction - float(observed)})
    fields = ["fold", "corridor_id", "segment_id", "issue_quarter", "target_quarter", "observed", "model", "prediction", "error"]
    output = root / config["paths"]["outputs"] / "results"
    write_csv(output / "predictions.csv", predictions, fields)
    metrics = {}
    for model in sorted({p["model"] for p in predictions}):
        chosen = [p for p in predictions if p["model"] == model]
        metrics[model] = regression_metrics([float(p["observed"]) for p in chosen], [float(p["prediction"]) for p in chosen])
    write_json(output / "baseline_metrics.json", metrics)
    print(f"evaluate: wrote {len(predictions)} baseline predictions")
    return 0


def roads(args: argparse.Namespace) -> int:
    config, root = _config(args)
    report = import_roads(config, root)
    print(f"roads: {report['source_centerline_count']} centerlines, {report['derived_segment_count']} segments")
    return 0


def satellite(args: argparse.Namespace) -> int:
    config, root = _config(args)
    report = inventory_pilot_scenes(config, root)
    print(f"satellite: {report['scene_count']} pilot scenes indexed")
    return 0


def weather_plan(args: argparse.Namespace) -> int:
    config, root = _config(args)
    report = plan_weather_requests(config, root)
    print(f"weather: {report['unique_expected_grid_cells']} unique expected cells; {report['retrieval_status']}")
    return 0


def weather_retrieve(args: argparse.Namespace) -> int:
    config, root = _config(args)
    report = retrieve_weather_pilot(config, root)
    print(f"weather retrieval: {report['status']}")
    return 0


def synthetic(args: argparse.Namespace) -> int:
    config, root = _config(args)
    panel, manifest = create_synthetic_experiment(config, root)
    base = root / config["paths"]["outputs"] / "synthetic"
    experiment = run_experiments(panel, manifest, base / "results", config, synthetic=True)
    report = build_reports(base / "results" / "predictions.csv", base / "reporting", config["large_change_threshold_pp"], synthetic=True)
    print(f"synthetic fixture: {experiment['prediction_count']} predictions, {report['metrics_rows']} metric rows")
    return 0


def weather_aggregate(args: argparse.Namespace) -> int:
    config, root = _config(args)
    count = aggregate_weather_pilot(config, root)
    print(f"weather aggregation: {count} segment-quarter rows")
    return 0


def weather_archive(args: argparse.Namespace) -> int:
    config, root = _config(args)
    report = run_weather_archive(config, root, limit=0 if args.snapshot else args.limit, snapshot=args.snapshot)
    print(f"weather archive: {report['row_count']} segment-quarter rows")
    return 2 if any(batch["status"] != "validated" for batch in report["batches"]) else 0


def access_check(args: argparse.Namespace) -> int:
    config, root = _config(args)
    cdse = check_cdse(config, root)
    cds = check_cds(config, root)
    print(f"CDSE: {cdse['status']}; CDS: {cds['status']}")
    return 0 if cdse["status"] == cds["status"] == "sample_verified" else 2


def satellite_review(args: argparse.Namespace) -> int:
    from .satellite_review import build_satellite_review

    coverage = build_satellite_review(*_config(args))
    print(f"satellite review: {len(coverage)} quarters exported")
    return 0 if len(coverage) == 2 and all(row["status"] == "complete" for row in coverage) else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mheel")
    parser.add_argument("--config", default="configs/project.json")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("satellite-review").set_defaults(function=satellite_review)
    subparsers.add_parser("weather-aggregate").set_defaults(function=weather_aggregate)
    archive = subparsers.add_parser("weather-archive")
    archive.add_argument("--limit", type=int, default=0, help="maximum new CDS requests this run")
    archive.add_argument("--snapshot", action="store_true", help="audit cached data into a separate output directory")
    archive.set_defaults(function=weather_archive)
    for name, function in (("inventory", inventory), ("import-roads", roads), ("satellite-inventory", satellite), ("weather-plan", weather_plan), ("weather-retrieve", weather_retrieve), ("access-check", access_check), ("validate-panel", validate), ("split", split), ("evaluate", evaluate), ("synthetic-experiment", synthetic)):
        command = subparsers.add_parser(name)
        command.set_defaults(function=function)
    args = parser.parse_args(argv)
    return args.function(args)


if __name__ == "__main__":
    raise SystemExit(main())
