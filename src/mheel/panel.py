from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from .quarters import next_quarter, parse_quarter

KEY = ("target_version", "corridor_id", "segment_id", "issue_quarter")


def validate_panel(rows: list[dict[str, str]]) -> dict[str, Any]:
    errors: list[str] = []
    counts = Counter(tuple(row.get(field, "") for field in KEY) for row in rows)
    duplicates = [key for key, count in counts.items() if count > 1]
    if duplicates:
        errors.append(f"duplicate panel keys: {len(duplicates)}")
    for index, row in enumerate(rows, 2):
        try:
            expected = next_quarter(row["issue_quarter"])
            if row.get("target_quarter") != expected:
                errors.append(f"row {index}: target_quarter must be {expected}")
            issue_year, _ = parse_quarter(row["issue_quarter"])
            target_year, _ = parse_quarter(row["target_quarter"])
            if target_year < issue_year:
                errors.append(f"row {index}: target precedes issue")
            for field in ("sand_percent", "target_sand_percent", "valid_coverage"):
                value = row.get(field, "")
                if value != "":
                    number = float(value)
                    upper = 1 if field == "valid_coverage" else 100
                    if not 0 <= number <= upper:
                        errors.append(f"row {index}: {field} outside [0,{upper}]")
            cutoff = row.get("feature_cutoff_utc", "")
            latest = row.get("latest_observation_utc", "")
            if cutoff and latest and datetime.fromisoformat(latest.replace("Z", "+00:00")) > datetime.fromisoformat(cutoff.replace("Z", "+00:00")):
                errors.append(f"row {index}: latest observation exceeds feature cutoff")
        except (KeyError, ValueError) as exc:
            errors.append(f"row {index}: {exc}")
    return {"valid": not errors, "row_count": len(rows), "errors": errors}

