from __future__ import annotations

import re

QUARTER = re.compile(r"^(\d{4})Q([1-4])$")


def parse_quarter(value: str) -> tuple[int, int]:
    match = QUARTER.fullmatch(value)
    if not match:
        raise ValueError(f"invalid quarter {value!r}; expected YYYYQ1..YYYYQ4")
    return int(match.group(1)), int(match.group(2))


def next_quarter(value: str) -> str:
    year, quarter = parse_quarter(value)
    return f"{year + (quarter == 4)}Q{1 if quarter == 4 else quarter + 1}"


def previous_year_same_quarter(value: str) -> str:
    year, quarter = parse_quarter(value)
    return f"{year - 1}Q{quarter}"


def quarters(start_year: int, end_year: int) -> list[str]:
    return [f"{year}Q{quarter}" for year in range(start_year, end_year + 1) for quarter in range(1, 5)]

