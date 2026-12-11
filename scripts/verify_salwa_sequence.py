"""Verify the exact Al-Ahsa–Salwa 2021 Q1 → Q2 → Q3 model input."""
from math import isclose

from mheel.io import load_config, read_csv, write_json


def main():
    config, root = load_config("configs/project.json")
    outputs = root / config["paths"]["outputs"]
    base = outputs / "exploratory" / "real_targets"
    segment = "ahsa_salwa-s0001"
    periods = ("2021Q1", "2021Q2", "2021Q3")
    selected = {row["quarter"]: row for row in read_csv(base / "targets.csv")
                if row["segment_id"] == segment and row["quarter"] in periods
                and row["composite_status"] == "complete" and row["qa_status"] == "eligible"}
    if set(selected) != set(periods):
        raise SystemExit("sequence pending: requires three complete, eligible composites")
    [panel] = [row for row in read_csv(base / "panel.csv")
               if row["segment_id"] == segment and row["issue_quarter"] == periods[1]]
    [weather] = [row for row in read_csv(root / "data/processed/weather_archive.csv")
                 if row["segment_id"] == segment and row["issue_quarter"] == periods[1]]
    assert (panel["lag_quarter"], panel["issue_quarter"], panel["target_quarter"]) == periods
    assert panel["feature_cutoff_utc"] == weather["feature_cutoff_utc"] == "2021-06-30T23:59:59+00:00"
    assert panel["weather_sha256"] == weather["sha256"]
    for field, quarter in zip(("sand_lag2", "sand_percent", "target_sand_percent"), periods, strict=True):
        assert isclose(float(panel[field]), float(selected[quarter]["sand_percent"]))
    matches = [row for row in read_csv(base / "matched_split.csv")
               if row["segment_id"] == segment and row["issue_quarter"] == periods[1]]
    assert sum(row["role"] == "train" for row in matches) == 3
    assert all(row["role"] == "dropped" for row in matches if row["held_out_corridor"] == "ahsa_salwa")
    write_json(base / "salwa_2021_sequence_verification.json", {"panel_row": panel, "matched_assignments": matches})
    print("verified one exact-next-quarter row and its held-out assignments")


if __name__ == "__main__":
    main()
