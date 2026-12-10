from __future__ import annotations

from collections import defaultdict

from .quarters import previous_year_same_quarter


def persistence(row: dict[str, str]) -> float | None:
    value = row.get("sand_percent", "")
    return None if value == "" else float(value)


def seasonal_naive(rows: list[dict[str, str]]) -> list[float | None]:
    history: dict[tuple[str, str, str], float] = {}
    for row in rows:
        value = row.get("target_sand_percent", "")
        if value != "":
            history[(row["corridor_id"], row["segment_id"], row["target_quarter"])] = float(value)
    return [history.get((row["corridor_id"], row["segment_id"], previous_year_same_quarter(row["target_quarter"]))) for row in rows]

