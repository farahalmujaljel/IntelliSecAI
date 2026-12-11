"""Validate and stage reviewer-supplied observations without freezing a target."""
import argparse
from datetime import date
from pathlib import Path

from mheel.io import read_csv, sha256, write_csv, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("reviewed_csv", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    rows = read_csv(args.reviewed_csv)
    if not rows:
        parser.error("reviewed CSV is empty")
    labels = {"sand", "bright_bare_soil", "vegetation", "built_surface", "other_non_sand", "uncertain"}
    required = {"sample_id", "sample_group", "split", "reference_source", "reference_acquisition_date",
                "label", "confidence", "annotator", "evidence_type"}
    groups = {}
    seen = set()
    counts = {}
    for line, row in enumerate(rows, 2):
        if not all((row.get(field) or "").strip() for field in required):
            parser.error(f"row {line} is missing reviewer evidence")
        if row["split"] not in {"development", "assessment"} or row["label"] not in labels:
            parser.error(f"row {line} has an unknown split or label")
        if row["evidence_type"] not in {"independent", "internal_qa"}:
            parser.error(f"row {line} has an unknown evidence type")
        try:
            date.fromisoformat(row["reference_acquisition_date"])
        except ValueError:
            parser.error(f"row {line} requires an ISO acquisition date")
        key = (row["sample_id"], row["annotator"])
        if key in seen or groups.setdefault(row["sample_group"], row["split"]) != row["split"]:
            parser.error(f"row {line} repeats a review or leaks a group across splits")
        seen.add(key)
        category = f'{row["split"]}:{row["evidence_type"]}'
        counts[category] = counts.get(category, 0) + 1
    write_csv(args.output_directory / "reviewed_labels.csv", rows, list(rows[0]))
    write_json(args.output_directory / "reference_import.json", {
        "input_sha256": sha256(args.reviewed_csv), "counts": counts, "target_frozen": False,
    })


if __name__ == "__main__":
    main()
