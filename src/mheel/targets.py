from __future__ import annotations

from typing import Any


def sand_cover_percent(sand_area: float, non_sand_area: float, unknown_area: float = 0.0) -> dict[str, Any]:
    if min(sand_area, non_sand_area, unknown_area) < 0:
        raise ValueError("areas cannot be negative")
    valid = sand_area + non_sand_area
    total = valid + unknown_area
    return {
        "sand_percent": None if valid == 0 else 100.0 * sand_area / valid,
        "valid_area": valid,
        "total_area": total,
        "valid_coverage": None if total == 0 else valid / total,
    }


def apply_coverage_rule(result: dict[str, Any], minimum: float) -> dict[str, Any]:
    if not 0 <= minimum <= 1:
        raise ValueError("minimum coverage must be between 0 and 1")
    output = dict(result)
    coverage = output.get("valid_coverage")
    if coverage is None or coverage < minimum:
        output["sand_percent"] = None
        output["qa_status"] = "insufficient_coverage"
    else:
        output["qa_status"] = "eligible"
    return output

