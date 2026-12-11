from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from math import cos, pi, sin
from typing import Any

from .quarters import next_quarter, parse_quarter

KEY = ("target_version", "corridor_id", "segment_id", "issue_quarter")


def quarter_cutoff(quarter: str) -> datetime:
    year, number = parse_quarter(next_quarter(quarter))
    return datetime(year, (number - 1) * 3 + 1, 1, tzinfo=timezone.utc) - timedelta(seconds=1)


def _timestamp(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.utcoffset() != timedelta(0):
        raise ValueError("expected a UTC timestamp")
    return result


def assemble_panel(targets, weather, version):
    def index(rows, quarter_field):
        result = {}
        for row in rows:
            key = (row["corridor_id"], row["segment_id"], row[quarter_field])
            parse_quarter(key[2])
            if key in result:
                raise ValueError(f"duplicate source key: {key}")
            result[key] = row
        return result

    target_index = index(targets, "quarter")
    weather_index = index(weather, "issue_quarter")
    if not target_index:
        raise ValueError("no approved targets available")
    output = []
    for (corridor, segment, quarter), observed in sorted(target_index.items()):
        if observed["target_version"] != version:
            raise ValueError("target version does not match approved configuration")
        _, season = parse_quarter(quarter)
        following = next_quarter(quarter)
        year, number = parse_quarter(quarter)
        previous = f"{year - 1}Q4" if number == 1 else f"{year}Q{number - 1}"
        subsequent = target_index.get((corridor, segment, following), {})
        lag = target_index.get((corridor, segment, previous), {})
        met = weather_index.get((corridor, segment, quarter), {})
        cutoff = quarter_cutoff(quarter)
        if met and (met["target_quarter"] != following
                    or _timestamp(met["feature_cutoff_utc"]) != cutoff):
            raise ValueError("weather row has an incompatible forecast cutoff")
        timestamps = [_timestamp(observed["latest_observation_utc"])]
        if met:
            timestamps.append(_timestamp(met["latest_observation_utc"]))
        eligible = observed["qa_status"] == "eligible"
        output.append({
            "data_status": "research", "target_version": version,
            "corridor_id": corridor, "segment_id": segment, "issue_quarter": quarter,
            "target_quarter": following, "lag_quarter": previous, "feature_cutoff_utc": cutoff.isoformat(),
            "latest_observation_utc": max(timestamps).isoformat(),
            "sand_percent": observed["sand_percent"] if eligible else "",
            "target_sand_percent": subsequent.get("sand_percent", "") if subsequent.get("qa_status") == "eligible" else "",
            "sand_lag2": lag.get("sand_percent", "") if lag.get("qa_status") == "eligible" else "",
            "season_sin": sin(2 * pi * (season - 1) / 4), "season_cos": cos(2 * pi * (season - 1) / 4),
            "valid_coverage": observed["valid_coverage"], "qa_status": observed["qa_status"],
            "provenance_id": observed["provenance_id"],
            "target_provenance_id": subsequent.get("provenance_id", ""),
            "weather_artifact": met.get("artifact", ""), "weather_sha256": met.get("sha256", ""),
            **{name: value for name, value in met.items() if name.startswith("weather_")},
        })
    audit = validate_panel(output)
    if not audit["valid"]:
        raise ValueError("; ".join(audit["errors"]))
    return output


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

