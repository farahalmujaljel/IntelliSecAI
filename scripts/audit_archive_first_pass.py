"""Measure queue output and estimate the catalogue/weather ceiling of the first pass."""
import argparse
import json
from time import time

from mheel.experiments import WEATHER_NUMERIC
from mheel.io import load_config, read_csv, write_json
from mheel.quarters import next_quarter
from mheel.splits import build_loco_manifests


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-epoch", required=True, type=int)
    args = parser.parse_args()
    config, root = load_config("configs/project.json")
    output = root / config["paths"]["outputs"]
    sat = output / "satellite"
    weather = read_csv(root / "data/processed/weather_archive.csv")
    keys = {(row["segment_id"], row["issue_quarter"]) for row in weather
            if all(row.get(field, "") != "" for field in WEATHER_NUMERIC)}
    rows, selected = [], {}
    for corridor in config["corridors"]:
        key = corridor["id"]
        files = sorted((sat / "archive_inventory" / key).glob("*.json"))
        available = {}
        for path in files:
            catalog = json.loads(path.read_text())
            if catalog["summary"]["status"] == "catalogue_complete":
                available[path.stem] = {segment for scene in catalog["scenes"] for segment in scene["segment_ids"]}
        if not available:
            continue
        common = set.intersection(*available.values())
        if not common:
            continue
        segment = min(common, key=lambda value: (-sum((value, period) in keys for period in available), value))
        selected[key] = segment
        quarters = sorted(available)
        for lag, issue, target in zip(quarters, quarters[1:], quarters[2:]):
            if next_quarter(lag) == issue and next_quarter(issue) == target and (segment, issue) in keys:
                rows.append({"corridor_id": key, "segment_id": segment, "issue_quarter": issue,
                             "target_quarter": target})
    roles = build_loco_manifests(rows, config)
    ceilings = {}
    for corridor in config["corridors"]:
        fold = "holdout_" + corridor["id"]
        ceilings[fold] = {name: sum(row["fold"] == fold and row["role"] == name for row in roles)
                          for name in ("train", "validation", "test")}
    now = time()
    hours = (now - args.start_epoch) / 3600
    if hours <= 0:
        parser.error("measurement window must start in the past")
    state_path = sat / "bounded_archive_queue.json"
    queue = json.loads(state_path.read_text()) if state_path.exists() else {}
    complete = sum(status == "complete" for status in queue.values())
    split = json.loads((output / "exploratory/real_targets/split_support.json").read_text())
    eligible = split["matched_rows"]
    write_json(sat / "first_pass_audit.json", {
        "catalogue_weather_ceiling_only": ceilings, "selected_segments": selected,
        "status": "ceilings assume all required composites pass; realized split audited separately",
        "queue_observation": {"start_epoch": args.start_epoch, "end_epoch": now, "hours": hours,
                              "complete_composites": complete, "eligible_rows": eligible,
                              "complete_composites_per_hour": complete / hours,
                              "eligible_rows_per_hour": eligible / hours},
    })


if __name__ == "__main__":
    main()
