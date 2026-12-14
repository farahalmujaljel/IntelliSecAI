import unittest

import pandas as pd

from mheel.reporting import matched_subset_metrics


def _row(segment, model, observed, prediction, corridor="a"):
    return {"fold": "holdout_a", "corridor_id": corridor, "segment_id": segment, "issue_quarter": "2025Q1",
            "target_quarter": "2025Q2", "model": model, "observed": observed, "prediction": prediction}


class MatchedSubsetMetricsTest(unittest.TestCase):
    def test_only_rows_every_model_predicted_are_scored(self):
        frame = pd.DataFrame([
            _row("s1", "persistence", 50, 52), _row("s1", "seasonal_naive", 50, 46),
            _row("s2", "persistence", 40, 60),  # no seasonal-naive prediction: excluded
        ])
        rows, matched = matched_subset_metrics(frame)
        self.assertEqual(matched, 1)
        pooled = {r["model"]: r for r in rows if r["corridor_id"] == "POOLED_ROWS"}
        self.assertEqual(pooled["persistence"]["n"], 1)
        self.assertEqual(pooled["persistence"]["mae_pp"], 2)
        self.assertEqual(pooled["seasonal_naive"]["mae_pp"], 4)

    def test_no_common_rows_gives_empty_table(self):
        frame = pd.DataFrame([_row("s1", "persistence", 50, 52), _row("s2", "seasonal_naive", 40, 41)])
        self.assertEqual(matched_subset_metrics(frame), ([], 0))


if __name__ == "__main__":
    unittest.main()
