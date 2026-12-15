"""Repeatability and coverage diagnostics over the public-COG composites.

For every segment-quarter with saved per-scene windows, the validated scenes
are split by date into two disjoint alternating halves. Each half is
composited with the archive's per-pixel median and mapped with the
configured (unapproved) sand rule. The half-to-half difference is the
within-quarter noise floor that a quarter-to-quarter change must exceed to be
read as signal. Coverage sensitivity counts the segment-quarters each
candidate minimum valid-coverage cutoff would keep.

Outputs are diagnostics under outputs/review/target_validation_provisional/;
they neither freeze the rule nor approve any target.
"""
import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from mheel.cog_archive import segment_grid

from mheel.imagery import DEFAULT_VALID_SCL, provisional_sand_rule, quarterly_median
from mheel.io import load_config, write_csv, write_json
from mheel.quarters import next_quarter

CUTOFFS = [0.5, 0.7, 0.8, 0.9, 0.95]


def sand_percent(stacks, masks, inside, rule):
    bands = [quarterly_median([stack[band] for stack in stacks], masks)[0] for band in range(3)]
    valid = np.any(masks, axis=0) & inside
    if not valid.any():
        return None, 0.0
    classes = provisional_sand_rule(*bands, valid, **rule)
    return 100.0 * classes["sand"].sum() / valid.sum(), valid.sum() / inside.sum()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/paper_2027.json")
    parser.add_argument("--rule-json", help="JSON object or file containing provisional rule parameters")
    parser.add_argument("--name", default="configured", help="output subdirectory label")
    parser.add_argument("--quarters", nargs="*", help="only process these quarter labels")
    args = parser.parse_args()
    root = Path.cwd()
    config, _ = load_config(root / args.config)
    rule = config["target"].get("rule_parameters") or {}
    if args.rule_json:
        candidate = args.rule_json
        path = Path(candidate)
        rule = json.loads(path.read_text() if path.is_file() else candidate)
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id")
    runs = sorted((root / "outputs/satellite/cog_archive_review/_runs").glob("*/*.json"))
    if args.quarters:
        runs = [p for p in runs if p.stem in set(args.quarters)]
    rows = []
    for run_path in runs:
        run = json.loads(run_path.read_text())
        corridor, quarter = run["corridor_id"], run["quarter"]
        windows = root / run["scene_windows"]
        scenes = {scene["scene_id"]: scene for scene in run["scenes"] if scene.get("status") == "validated"}
        by_segment = {}
        inventory = json.loads((root / "outputs/satellite/archive_inventory" / corridor / f"{quarter}.json").read_text())
        for scene in sorted(inventory["scenes"], key=lambda item: item["acquisition_utc"]):
            for segment in scene["segment_ids"]:
                by_segment.setdefault(segment, []).append(scene["scene_id"])
        for segment, listed in sorted(by_segment.items()):
            if segment not in buffers.index:
                continue
            inside = segment_grid(buffers.geometry[segment])["inside"]
            stacks, masks = [], []
            for scene_id in listed:
                if scene_id not in scenes:
                    continue
                assets = scenes[scene_id]["assets"]["B04_10m"]
                with np.load(windows / f"{scene_id}.npz", allow_pickle=False) as data:
                    dn, scl = data[f"{segment}__dn"], data[f"{segment}__scl"]
                stacks.append((dn.astype("float32") + assets["boa_offset"]) / assets["boa_quantification"])
                masks.append(inside & np.isin(scl, list(DEFAULT_VALID_SCL)) & (dn != 0).all(axis=0))
            row = {"corridor_id": corridor, "segment_id": segment, "quarter": quarter,
                   "scenes_expected": len(listed), "scenes_validated": len(stacks)}
            coverage_path = root / "outputs/satellite/cog_archive_review" / segment / quarter / "coverage.csv"
            if coverage_path.is_file():
                coverage_row = pd.read_csv(coverage_path).iloc[0]
                row["processing_substitutions"] = int(coverage_row.get("processing_substitutions", 0))
            full, coverage = sand_percent(stacks, masks, inside, rule) if stacks else (None, 0.0)
            row.update(valid_fraction=coverage, sand_percent=full)
            if len(stacks) >= 4:
                half_a, _ = sand_percent(stacks[0::2], masks[0::2], inside, rule)
                half_b, _ = sand_percent(stacks[1::2], masks[1::2], inside, rule)
                row.update(half_a=half_a, half_b=half_b,
                           half_abs_diff_pp=None if half_a is None or half_b is None else abs(half_a - half_b))
            rows.append(row)
    frame = pd.DataFrame(rows)
    output = root / "outputs/review/target_validation_provisional" / f"cog_repeatability_{args.name}"
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "segment_quarter_repeatability.csv", frame.to_dict("records"), list(frame.columns))
    lookup = frame.set_index(["segment_id", "quarter"]).sand_percent.to_dict()
    frame["next_quarter_change_pp"] = [
        None if lookup.get((row.segment_id, next_quarter(row.quarter))) is None or row.sand_percent is None
        else abs(lookup[(row.segment_id, next_quarter(row.quarter))] - row.sand_percent)
        for row in frame.itertuples()]
    summary = {"rule": "candidate rule (unapproved)" if args.rule_json else "configured provisional rule (unapproved)",
               "rule_parameters": rule, "quarters": sorted({run.stem for run in runs}),
               "segment_quarters": len(frame), "by_corridor": {}}
    for corridor, group in frame.groupby("corridor_id"):
        noise = group.half_abs_diff_pp.dropna()
        change = group.next_quarter_change_pp.dropna()
        summary["by_corridor"][corridor] = {
            "segment_quarters": len(group),
            "mean_sand_percent": float(group.sand_percent.mean()),
            "between_segment_sd_pp": float(group.groupby("segment_id").sand_percent.mean().std()),
            "sand_percent_quantiles": {
                str(quantile): float(group.sand_percent.quantile(quantile))
                for quantile in (0.0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0)
            },
            "near_saturation_counts": {
                str(threshold): int((group.sand_percent >= threshold).sum())
                for threshold in (90, 95, 98, 99, 99.5, 100)
            },
            "by_quarter": {
                quarter: {
                    "n": len(values),
                    "mean_sand_percent": float(values.sand_percent.mean()),
                    "at_100_percent": int((values.sand_percent >= 100).sum()),
                    "with_processing_substitutions": int(
                        (values["processing_substitutions"] > 0).sum()
                        if "processing_substitutions" in values else 0),
                }
                for quarter, values in group.groupby("quarter")
            },
            "half_diff_pp": {"n": len(noise), "median": float(noise.median()), "p90": float(noise.quantile(0.9))},
            "quarter_change_pp": {"n": len(change), "median": float(change.median()), "p90": float(change.quantile(0.9))},
            "share_change_above_p90_noise": float((change > noise.quantile(0.9)).mean()) if len(noise) and len(change) else None,
            "coverage_retained": {str(cut): int((group.valid_fraction >= cut).sum()) for cut in CUTOFFS},
        }
    write_json(output / "summary.json", summary)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
