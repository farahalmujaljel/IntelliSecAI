import pandas as pd
import pytest

from mheel.reporting import temporal_skill_metrics


def rows(model, predictions):
    data = []
    issue = [50, 60, 20, 30]
    observed = [55, 58, 30, 30]
    for i, (s, o, p) in enumerate(zip(issue, observed, predictions)):
        data.append({"fold": "f", "corridor_id": "c", "segment_id": f"s{i % 2}",
                     "issue_quarter": f"2024Q{i + 1}", "target_quarter": "2025Q1" if i < 2 else "2025Q2",
                     "sand_percent": s, "observed": o, "model": model, "prediction": p,
                     "absolute_error": abs(o - p)})
    return data


def test_persistence_has_zero_change_skill_and_perfect_model_full_skill():
    frame = pd.DataFrame(rows("persistence", [50, 60, 20, 30]) + rows("perfect", [55, 58, 30, 30])
                         + rows("biased", [52, 62, 22, 32]))
    out = {(r["model"], r["group"]): r for r in temporal_skill_metrics(frame, large_change_threshold=5)}
    p, perfect, biased = out[("persistence", "POOLED_ROWS")], out[("perfect", "POOLED_ROWS")], out[("biased", "POOLED_ROWS")]
    assert p["mae_skill_vs_persistence"] == 0 and p["change_r2"] < 0
    assert perfect["mae_skill_vs_persistence"] == 1 and perfect["change_r2"] == pytest.approx(1)
    assert perfect["within_segment_r2"] == pytest.approx(1)
    assert perfect["large_change_n"] == 2 and perfect["large_change_direction_accuracy"] == 1
    # constant +2 shift: same direction for the +5 change, wrong for the +10 one? both positive -> correct
    assert biased["large_change_direction_accuracy"] == 1
    assert ("perfect", "Q1") in out


def test_rows_missing_a_model_are_excluded():
    frame = pd.DataFrame(rows("persistence", [50, 60, 20, 30]) + rows("perfect", [55, 58, 30, 30])[:2])
    out = temporal_skill_metrics(frame, 5)
    assert all(r["n"] <= 2 for r in out)
