"""Check saved archive features, quarterly keys and their source checksums."""
import argparse
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

from mheel.io import load_config, read_csv, sha256
from mheel.panel import quarter_cutoff
from mheel.quarters import next_quarter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    _, root = load_config("configs/project.json")
    rows = read_csv(args.csv)
    keys = set()
    artifacts = {}
    counts = Counter()
    for row in rows:
        key = (row["corridor_id"], row["segment_id"], row["issue_quarter"])
        assert key not in keys
        keys.add(key)
        counts[row["corridor_id"]] += 1
        assert next_quarter(row["issue_quarter"]) == row["target_quarter"]
        assert datetime.fromisoformat(row["latest_observation_utc"]) <= quarter_cutoff(row["issue_quarter"])
        assert datetime.fromisoformat(row["feature_cutoff_utc"]) == quarter_cutoff(row["issue_quarter"])
        assert 2160 <= int(row["hour_count"]) <= 2208
        for name, value in row.items():
            if name.startswith("weather_") and value:
                assert math.isfinite(float(value))
        source = row["artifact"]
        if source not in artifacts:
            artifacts[source] = sha256(root / source)
        assert artifacts[source] == row["sha256"]
    assert rows
    print(f"{len(rows)} unique segment-quarter rows, {len(artifacts)} verified source archives")
    print(dict(sorted(counts.items())))


if __name__ == "__main__":
    main()
