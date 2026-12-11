"""Record weather gaps and potential held-out cohort exposure."""
from collections import Counter

import pandas as pd

from mheel.io import load_config, read_csv, write_csv, write_json
from mheel.quarters import next_quarter
from mheel.splits import build_loco_manifests


def main():
    config, root = load_config("configs/project.json")
    output = root / config["paths"]["outputs"]
    segments = read_csv(output / "weather/segment_grid_lookup.csv")
    weather = read_csv(root / "data/processed/weather_archive.csv")
    keys = {(row["segment_id"], row["issue_quarter"]) for row in weather}
    if len(keys) != len(weather):
        raise ValueError("duplicate weather segment-quarter keys")
    quarters = pd.period_range(config["archive"]["start"], config["archive"]["end"], freq="Q")
    missing = [
        {"corridor_id": row["corridor_id"], "segment_id": row["segment_id"],
         "issue_quarter": str(quarter), "target_quarter": next_quarter(str(quarter)),
         "grid_cell_id": row["grid_cell_id"]}
        for row in segments for quarter in quarters if (row["segment_id"], str(quarter)) not in keys
    ]
    in_archive = {str(quarter) for quarter in quarters}
    exposure = Counter((row["fold"], row["role"]) for row in build_loco_manifests(
        [row for row in missing if row["target_quarter"] in in_archive], config
    ) if row["role"] != "dropped")
    directory = output / "weather"
    fields = ["corridor_id", "segment_id", "issue_quarter", "target_quarter", "grid_cell_id"]
    write_csv(directory / "missing_segment_quarters.csv", missing, fields)
    write_json(directory / "matched_cohort_weather_exposure.json", {
        "status": "potential_exclusions_before_target_eligibility",
        "missing_weather_rows": len(missing),
        "matched_cohort_exposure": [{"fold": fold, "role": role, "potential_exclusions": count}
                                    for (fold, role), count in sorted(exposure.items())],
    })


if __name__ == "__main__":
    main()
