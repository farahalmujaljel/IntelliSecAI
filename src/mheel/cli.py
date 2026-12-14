from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from .inventory import run_inventory
from .geometry import import_roads
from .satellite import inventory_archive_scenes, inventory_pilot_scenes
from .weather import aggregate_weather_pilot, plan_weather_requests, retrieve_weather_pilot
from .experiments import run_experiments
from .fixtures import create_synthetic_experiment
from .reporting import build_reports
from .provider_access import check_cds, check_cdse
from .weather_archive import run_weather_archive
from .io import load_config, read_csv, write_csv, write_json
from .metrics import regression_metrics
from .models import persistence, seasonal_naive
from .panel import assemble_panel, validate_panel
from .splits import build_chronological_manifest, build_loco_manifests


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


def build_panel(args: argparse.Namespace) -> int:
    config, root = _config(args)
    target = config["target"]
    if target["minimum_valid_coverage"] is None or target["version"].endswith("unfrozen"):
        print("blocked: approved target version and coverage threshold are required", file=sys.stderr)
        return 2
    weather_path = root / "data/processed/weather_archive.csv"
    target_path = root / config["paths"]["targets"]
    if not target_path.is_file() or not weather_path.is_file():
        print("blocked: approved target table and validated archive weather required", file=sys.stderr)
        return 2
    targets = read_csv(target_path)
    if any(row["qa_status"] == "eligible" and not
           (target["minimum_valid_coverage"] <= float(row["valid_coverage"]) <= 1)
           for row in targets):
        print("blocked: eligible target below the approved coverage threshold", file=sys.stderr)
        return 2
    rows = assemble_panel(targets, read_csv(weather_path), target["version"])
    fields = list(dict.fromkeys(field for row in rows for field in row))
    write_csv(root / config["paths"]["panel"], rows, fields)
    print(f"built panel: {len(rows)} segment-quarter rows")
    return 0


def build_targets(args: argparse.Namespace) -> int:
    from .target_archive import build_targets as generate

    try:
        count = generate(*_config(args), exploratory=args.exploratory)
    except (ValueError, KeyError, OSError) as exc:
        print(f"blocked: {exc}", file=sys.stderr)
        return 2
    print(f"mapped targets: {count} rows")
    return 0 if count else 2


def research_experiment(args: argparse.Namespace) -> int:
    config, root = _config(args)
    target = config["target"]
    panel = root / config["paths"]["panel"]
    if target["minimum_valid_coverage"] is None or target["version"].endswith("unfrozen") or not panel.is_file():
        print("blocked: approved target configuration and real panel required", file=sys.stderr)
        return 2
    rows = read_csv(panel)
    if (not rows or not validate_panel(rows)["valid"] or
            any(row.get("data_status") != "research" or row.get("target_version") != target["version"] for row in rows)):
        print("blocked: panel provenance or validation gate failed", file=sys.stderr)
        return 2
    output = root / config["paths"]["outputs"] / "research"
    manifest = build_loco_manifests(rows, config)
    path = root / config["paths"]["outputs"] / "splits" / "loco_manifest.csv"
    if not path.is_file() or read_csv(path) != manifest:
        print("blocked: run split to freeze the current corridor holdout assignments", file=sys.stderr)
        return 2
    report = run_experiments(panel, path, output, config)
    if report["prediction_count"]:
        build_reports(output / "predictions.csv", output / "reporting", config["large_change_threshold_pp"])
    print(f"research experiment: {report['eligible_folds']} eligible folds")
    return 0 if report["eligible_folds"] == len(config["corridors"]) else 2


def exploratory_experiment(args: argparse.Namespace) -> int:
    config, root = _config(args)
    base = root / config["paths"]["outputs"] / "exploratory" / "real_targets"
    panel, splits = base / "panel.csv", base / "matched_split.csv"
    if not panel.is_file() or not splits.is_file() or not read_csv(splits):
        print("blocked: zero usable real pairs in the provisional matched split", file=sys.stderr)
        return 2
    from .io import sha256
    run = base / "runs" / f"{sha256(panel)[:12]}-{sha256(splits)[:12]}"
    report = run_experiments(panel, splits, run, config, exploratory=True)
    if report["prediction_count"]:
        build_reports(run / "predictions.csv", run / "reporting", config["large_change_threshold_pp"])
    print(f"exploratory real-data experiment: {report['eligible_folds']} eligible folds, {run}")
    return 0 if report["eligible_folds"] else 2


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
    manifests = build_chronological_manifest(rows, config)
    fields = ["fold", "held_out_corridor", "corridor_id", "segment_id", "issue_quarter", "target_quarter", "role", "reason"]
    output = root / config["paths"]["outputs"] / "splits"
    write_csv(output / "chronological_manifest.csv", manifests, fields)
    supplementary = build_loco_manifests(rows, config)
    write_csv(output / "loco_manifest.csv", supplementary, fields)
    counts = Counter((row["fold"], row["role"]) for row in manifests)
    write_json(output / "counts.json", {f"{fold}:{role}": count for (fold, role), count in sorted(counts.items())})
    print(f"split: wrote {len(manifests)} assignments")
    return 0


def evaluate(args: argparse.Namespace) -> int:
    config, root = _config(args)
    panel_path = root / config["paths"]["panel"]
    manifest_path = root / config["paths"]["outputs"] / "splits" / "chronological_manifest.csv"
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

    coverage = build_satellite_review(*_config(args), quick_q2=args.quick_q2)
    print(f"satellite review: {len(coverage)} quarters exported")
    if args.quick_q2:
        return 0 if coverage else 2
    return 0 if len(coverage) == 2 and all(row["status"] == "complete" for row in coverage) else 2


def satellite_archive_inventory(args: argparse.Namespace) -> int:
    result = inventory_archive_scenes(*_config(args))
    print(f"satellite archive inventory: {result['complete']}/{result['batches']} catalogue batches")
    return 0 if result["complete"] == result["batches"] else 2


def satellite_archive_batch(args: argparse.Namespace) -> int:
    from .satellite_archive import run_archive_batch

    config, root = _config(args)
    if args.corridor not in {item["id"] for item in config["corridors"]}:
        raise ValueError("unknown corridor")
    from .quarters import parse_quarter
    parse_quarter(args.quarter)
    count = run_archive_batch(config, root, args.corridor, args.quarter,
                              segment_limit=args.segments, scene_limit=args.scenes,
                              stage_bytes=args.stage_mib * 1024**2 if args.stage_mib else None,
                              checkpoint_only=args.checkpoint_only, share_scenes=args.share_scenes)
    print(f"archive review: attempted {count} segment-quarter batches")
    return 0


def satellite_cog_archive(args: argparse.Namespace) -> int:
    from .cog_archive import build_cog_quarter
    from .quarters import parse_quarter

    config, root = _config(args)
    corridors = [args.corridor] if args.corridor != "all" else [item["id"] for item in config["corridors"]]
    if any(corridor not in {item["id"] for item in config["corridors"]} for corridor in corridors):
        raise ValueError("unknown corridor")
    quarters = args.quarters or [path.stem for path in sorted(
        (root / config["paths"]["outputs"] / "satellite" / "archive_inventory" / corridors[0]).glob("????Q?.json"))]
    failures = 0
    for corridor in corridors:
        for quarter in quarters:
            parse_quarter(quarter)
            summary = build_cog_quarter(config, root, corridor, quarter, workers=args.workers,
                                        accept_other_processing=args.accept_other_processing)
            failures += summary["scenes_failed"]
            print(f"cog archive {corridor} {quarter}: {summary['complete']} complete, {summary['partial']} partial, "
                  f"{summary['scenes_failed']}/{summary['scenes_catalogued']} scenes failed", flush=True)
    return 0 if failures == 0 else 2


def pilot_forecast(args: argparse.Namespace) -> int:
    from .pilot_forecast import run_pilot_forecast

    result = run_pilot_forecast(*_config(args), full_only=args.full_only)
    if result is None:
        print("blocked: both pilot quarter composites and provenance are required", file=sys.stderr)
        return 2
    print(f"exploratory persistence: {result['absolute_difference_pp']:.4f} pp absolute difference")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mheel")
    parser.add_argument("--config", default="configs/paper_2027.json")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("satellite-archive-inventory").set_defaults(function=satellite_archive_inventory)
    def paper_audit(args):
        from .paper_audit import build_paper_audit
        result = build_paper_audit(*_config(args))
        print(f"paper audit: {result['segment_quarter_rows']} rows; "
              f"{result['eligible_forecast_rows']} eligible")
        return 0
    subparsers.add_parser("paper-audit").set_defaults(function=paper_audit)
    batch = subparsers.add_parser("satellite-archive-batch")
    batch.add_argument("corridor")
    batch.add_argument("quarter")
    batch.add_argument("--segments", type=int, default=1)
    batch.add_argument("--scenes", type=int)
    batch.add_argument("--stage-mib", type=int, help="cap temporary native bytes and retain verified lossless crops")
    batch.add_argument("--checkpoint-only", action="store_true", help="stop after committing a new lossless crop")
    batch.add_argument("--share-scenes", action="store_true", help="retain each staged product through all selected buffer crops")
    batch.set_defaults(function=satellite_archive_batch)
    cog = subparsers.add_parser("satellite-cog-archive", help="composites from public L2A COG buffer windows")
    cog.add_argument("corridor", help="corridor id or 'all'")
    cog.add_argument("quarters", nargs="*", help="e.g. 2021Q1; default every inventoried quarter")
    cog.add_argument("--workers", type=int, default=8)
    cog.add_argument("--accept-other-processing", action="store_true",
                     help="use a different ESA processing of the same acquisition when the exact product is not public")
    cog.set_defaults(function=satellite_cog_archive)
    pilot = subparsers.add_parser("pilot-forecast")
    pilot.add_argument("--full-only", action="store_true", help="require all catalogue scenes for both quarters")
    pilot.set_defaults(function=pilot_forecast)
    subparsers.add_parser("build-panel").set_defaults(function=build_panel)
    targets = subparsers.add_parser("build-targets")
    targets.add_argument("--exploratory", action="store_true")
    targets.set_defaults(function=build_targets)
    subparsers.add_parser("research-experiment").set_defaults(function=research_experiment)
    subparsers.add_parser("exploratory-experiment").set_defaults(function=exploratory_experiment)
    review = subparsers.add_parser("satellite-review")
    review.add_argument("--quick-q2", action="store_true", help="acquire the designated Q2 review scene in separate outputs")
    review.set_defaults(function=satellite_review)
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
