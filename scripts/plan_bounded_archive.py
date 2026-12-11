"""Schedule consecutive-quarter archive work across the configured split eras."""
import json

from mheel.io import load_config, read_csv, write_csv


def main():
    config, root = load_config("configs/project.json")
    output = root / config["paths"]["outputs"] / "satellite"
    weather = read_csv(root / "data/processed/weather_archive.csv")
    keys = {(row["segment_id"], row["issue_quarter"]) for row in weather}
    batches = {}
    for path in (output / "archive_inventory").glob("*/*.json"):
        catalog = json.loads(path.read_text())
        summary = catalog["summary"]
        if summary["status"] == "catalogue_complete":
            batches[(summary["corridor_id"], summary["quarter"])] = summary
    # Interleave a complete lag, issue and target triplet for each split era.
    eras = [("train", config["splits"]["train_target_years"]),
            ("validation", config["splits"]["validation_target_years"]),
            ("test", config["splits"]["test_target_years"])]
    ordered = []
    deferred = []
    for index in range(max(len(years) for _, years in eras)):
        for role, years in eras:
            if index >= len(years):
                continue
            year = years[index]
            for corridor in config["corridors"]:
                key = corridor["id"]
                for number in (1, 2, 3, 4):
                    quarter = f"{year}Q{number}"
                    item = batches.get((key, quarter))
                    if not item:
                        continue
                    checkpoint = output / "bounded_archive_review" / f"{key}_{quarter}_checkpoint.csv"
                    rows = read_csv(checkpoint) if checkpoint.exists() else []
                    row = {
                        "corridor_id": key, "quarter": quarter,
                        "sequence_step": ("lag", "issue", "target", "extension")[number - 1],
                        "year_target_role": role, "catalogue_scenes": item["scene_count"],
                        "catalogue_segments": item["segments_with_catalogue_scenes"],
                        "weather_segments": sum(segment.startswith(key + "-") and issue == quarter
                                                for segment, issue in keys),
                        "complete_segments": sum(row["status"] == "complete" for row in rows),
                        "partial_segments": sum(row["status"] == "partial" for row in rows),
                        "command": f".venv/bin/mheel satellite-archive-batch {key} {quarter} --stage-mib 400 --segments 1",
                    }
                    (deferred if number == 4 else ordered).append(row)
    ordered.extend(deferred)
    ordered = [{"priority": index, **row} for index, row in enumerate(ordered, 1)]
    if not ordered:
        raise ValueError("no completed catalogue batches")
    write_csv(output / "bounded_archive_schedule.csv", ordered, list(ordered[0]))
    print(f"{len(ordered)} catalogue batches scheduled")


if __name__ == "__main__":
    main()
