import importlib.util
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_forecast_rows_need_lag_issue_and_target():
    cov = load("coverage_rule_assessment")
    assert cov.previous_quarter("2022Q1") == "2021Q4" and cov.previous_quarter("2022Q3") == "2022Q2"
    quarters = ["2023Q3", "2023Q4", "2024Q1", "2024Q2"]
    passing = {("ahsa_salwa-s0001", q) for q in quarters} | {("ahsa_salwa-s0002", q) for q in quarters if q != "2024Q1"}
    splits = {"train_target_years": [2023], "validation_target_years": [2024], "test_target_years": [2025]}
    out = cov.forecast_rows(passing, ["ahsa_salwa-s0001", "ahsa_salwa-s0002"], quarters, splits)
    # s0001: issue 2023Q4 -> 2024Q1, issue 2024Q1 -> 2024Q2; s0002 loses both because 2024Q1 is missing
    assert out == {"ahsa_salwa": {"validation": {"rows": 2, "segments": 1, "target_quarters": 2}}}


def test_one_pixel_shift_moves_values_and_pads_with_nan():
    tr = load("temporal_reliability")
    bands = np.arange(12, dtype=float).reshape(1, 3, 4)
    moved = tr.shifted(bands, 1, 0)
    assert np.isnan(moved[0, 0]).all() and (moved[0, 1] == bands[0, 0]).all()
    moved = tr.shifted(bands, 0, -1)
    assert np.isnan(moved[0, :, -1]).all() and (moved[0, :, 0] == bands[0, :, 1]).all()
