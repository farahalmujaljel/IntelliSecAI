import unittest

from mheel.metrics import regression_metrics
from mheel.panel import validate_panel
from mheel.splits import build_chronological_manifest, build_loco_manifests


CONFIG = {
    "corridors": [{"id": "a"}, {"id": "b"}],
    "splits": {"train_target_years": [2021, 2022, 2023], "validation_target_years": [2024], "test_target_years": [2025]},
}


def row(corridor="a", issue="2024Q4", target="2025Q1", segment="s1"):
    return {"target_version": "v1", "corridor_id": corridor, "segment_id": segment,
            "issue_quarter": issue, "target_quarter": target, "sand_percent": "20",
            "target_sand_percent": "25", "valid_coverage": "0.9"}


class PanelSplitMetricTests(unittest.TestCase):
    def test_duplicate_and_alignment_checks(self):
        self.assertTrue(validate_panel([row()])["valid"])
        self.assertFalse(validate_panel([row(), row()])["valid"])
        self.assertFalse(validate_panel([row(target="2025Q2")])["valid"])
        cutoff = row()
        cutoff.update({"feature_cutoff_utc": "2024-12-31T00:00:00Z", "latest_observation_utc": "2025-01-01T00:00:00Z"})
        self.assertFalse(validate_panel([cutoff])["valid"])

    def test_missing_target_is_preserved_as_valid_missingness(self):
        missing = row()
        missing["target_sand_percent"] = ""
        self.assertTrue(validate_panel([missing])["valid"])

    def test_holdout_never_trains(self):
        rows = [row("a", "2022Q4", "2023Q1"), row("b", "2022Q4", "2023Q1"), row("a")]
        manifest = build_loco_manifests(rows, CONFIG)
        holdout_a = [item for item in manifest if item["held_out_corridor"] == "a"]
        self.assertFalse(any(item["corridor_id"] == "a" and item["role"] in {"train", "validation"} for item in holdout_a))
        self.assertTrue(any(item["corridor_id"] == "a" and item["role"] == "test" for item in holdout_a))

    def test_primary_chronological_split_pools_corridors_without_future_leakage(self):
        rows = [row("a", "2022Q4", "2023Q1"), row("b", "2023Q4", "2024Q1"), row("a")]
        manifest = build_chronological_manifest(rows, CONFIG)
        self.assertEqual([item["role"] for item in manifest], ["train", "validation", "test"])
        self.assertEqual({item["fold"] for item in manifest}, {"chronological_primary"})
        self.assertEqual({item["corridor_id"] for item in manifest}, {"a", "b"})

    def test_metrics(self):
        metrics = regression_metrics([0, 10], [2, 8])
        self.assertEqual(metrics["mae_pp"], 2)
        self.assertEqual(metrics["rmse_pp"], 2)


if __name__ == "__main__":
    unittest.main()

