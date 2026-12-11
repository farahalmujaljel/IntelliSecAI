import pytest

from mheel.panel import assemble_panel, quarter_cutoff
from mheel.quarters import next_quarter


def target(quarter, value):
    return {"corridor_id": "c", "segment_id": "s", "quarter": quarter,
            "target_version": "v1", "latest_observation_utc": quarter_cutoff(quarter).isoformat(),
            "sand_percent": str(value), "valid_coverage": "1", "qa_status": "eligible",
            "provenance_id": quarter}


def weather(quarter, rain):
    cutoff = quarter_cutoff(quarter).isoformat()
    return {"corridor_id": "c", "segment_id": "s", "issue_quarter": quarter,
            "target_quarter": next_quarter(quarter), "feature_cutoff_utc": cutoff,
            "latest_observation_utc": cutoff, "weather_rainfall_sum_m": str(rain)}


def test_exact_quarter_join_does_not_carry_targets_or_weather():
    rows = assemble_panel([target("2024Q1", 10), target("2024Q3", 35)],
                          [weather("2024Q1", 1), weather("2024Q2", 99)], "v1")
    assert rows[0]["target_quarter"] == "2024Q2"
    assert rows[0]["target_sand_percent"] == ""
    assert rows[0]["weather_rainfall_sum_m"] == "1"
    assert "weather_rainfall_sum_m" not in rows[1]


def test_duplicate_weather_join_fails():
    with pytest.raises(ValueError, match="duplicate source key"):
        assemble_panel([target("2024Q1", 10)], [weather("2024Q1", 1)] * 2, "v1")


def test_post_cutoff_weather_fails():
    met = weather("2024Q1", 1)
    met["latest_observation_utc"] = "2024-04-01T00:00:00+00:00"
    with pytest.raises(ValueError, match="latest observation exceeds"):
        assemble_panel([target("2024Q1", 10)], [met], "v1")
