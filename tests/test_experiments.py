import csv
import json
import tempfile
import unittest
from pathlib import Path

import joblib

from mheel.experiments import run_experiments
from mheel.io import sha256, write_csv


class ExperimentTests(unittest.TestCase):
    def test_matched_rows_and_reproducibility(self):
        config = {"seed": 7}
        fields = ["corridor_id", "segment_id", "issue_quarter", "target_quarter", "target_sand_percent", "sand_percent", "sand_lag2", "season_sin", "season_cos", "weather_wind_mean_ms", "weather_wind_max_ms", "weather_temperature_mean_k", "weather_rainfall_sum_m", "weather_relative_humidity_mean", "valid_coverage", "provenance_id", "data_status"]
        panel = []
        manifest = []
        roles = ["train"] * 12 + ["validation"] * 5 + ["test"] * 5
        for index, role in enumerate(roles):
            row = {"corridor_id": "a" if role != "test" else "b", "segment_id": f"s{index}", "issue_quarter": f"202{index % 5}Q1", "target_quarter": f"202{index % 5}Q2", "target_sand_percent": 20 + index, "sand_percent": 19 + index, "sand_lag2": 18 + index, "season_sin": 1, "season_cos": 0, "weather_wind_mean_ms": 4 + index / 10, "weather_wind_max_ms": 8, "weather_temperature_mean_k": 300, "weather_rainfall_sum_m": 0.01, "weather_relative_humidity_mean": 40, "valid_coverage": 0.9, "provenance_id": f"fixture-{index}", "data_status": "synthetic_fixture_not_research"}
            panel.append(row)
            manifest.append({"fold": "holdout_b", "held_out_corridor": "b", "corridor_id": row["corridor_id"], "segment_id": row["segment_id"], "issue_quarter": row["issue_quarter"], "target_quarter": row["target_quarter"], "role": role, "reason": "fixture"})
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            write_csv(root / "panel.csv", panel, fields)
            write_csv(root / "manifest.csv", manifest, list(manifest[0]))
            run_experiments(root / "panel.csv", root / "manifest.csv", root / "one", config, synthetic=True)
            run_experiments(root / "panel.csv", root / "manifest.csv", root / "two", config, synthetic=True)
            one = (root / "one/predictions.csv").read_text()
            two = (root / "two/predictions.csv").read_text()
            self.assertEqual(one, two)
            rows = list(csv.DictReader(one.splitlines()))
            keys = {}
            for row in rows:
                keys.setdefault(row["model"], set()).add((row["segment_id"], row["target_quarter"]))
            self.assertEqual(keys["xgboost_sand_season"], keys["xgboost_weather"])
            artifacts = json.loads((root / "one/model_artifacts.json").read_text())
            self.assertEqual(len(artifacts), 4)
            self.assertIn("random_forest_weather", {a["model"] for a in artifacts})
            for record in artifacts:
                path = root / "one" / record["artifact"]
                self.assertEqual(sha256(path), record["sha256"])
                bundle = joblib.load(path)
                self.assertTrue(bundle["synthetic"])
                self.assertEqual(bundle["fold"], "holdout_b")


if __name__ == "__main__":
    unittest.main()
