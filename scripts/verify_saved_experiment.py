"""Reopen a local experiment and reproduce predictions from its fitted pipelines."""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from mheel.io import sha256


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("panel", type=Path)
    parser.add_argument("split", type=Path)
    parser.add_argument("--reporting", type=Path, help="metrics folder; default RESULTS/reporting")
    args = parser.parse_args()
    manifest = json.loads((args.results / "frozen_run_manifest.json").read_text())
    assert sha256(args.panel) == manifest["panel_sha256"]
    assert sha256(args.split) == manifest["split_sha256"]
    predictions = pd.read_csv(args.results / "predictions.csv")
    keys = ["corridor_id", "segment_id", "issue_quarter", "target_quarter"]
    assert not predictions.duplicated(["fold", "model", *keys]).any()
    assert predictions.prediction.between(0, 100).all()
    assert np.allclose(predictions.error, predictions.prediction - predictions.observed)
    assert np.allclose(predictions.absolute_error, predictions.error.abs())
    assert np.allclose(predictions.loc[predictions.model == "persistence", "prediction"],
                       predictions.loc[predictions.model == "persistence", "sand_percent"])
    panel = pd.read_csv(args.panel)
    manifest_rows = pd.read_csv(args.split)
    from mheel.experiments import CORE_NUMERIC, WEATHER_NUMERIC
    matched = manifest_rows.merge(panel, on=keys, how="left", validate="many_to_one").dropna(
        subset=["target_sand_percent", *CORE_NUMERIC, *WEATHER_NUMERIC]
    )
    for fold, entry in manifest["folds"].items():
        for role, saved_count in entry["counts"].items():
            group = matched[(matched.fold == fold) & (matched.role == role)]
            assert len(group) == saved_count
            if "unique_segments" in entry:
                assert len(group[["corridor_id", "segment_id"]].drop_duplicates()) == entry["unique_segments"][role]
    checked = 0
    for record in json.loads((args.results / "model_artifacts.json").read_text()):
        path = args.results / record["artifact"]
        assert sha256(path) == record["sha256"]
        bundle = joblib.load(path)
        assert bundle["synthetic"] == manifest["synthetic"]
        saved = predictions[(predictions.fold == bundle["fold"]) & (predictions.model == bundle["model"])]
        data = saved[keys + ["prediction"]].merge(panel, on=keys, validate="one_to_one")
        assert len(data) == len(saved)
        direct = np.clip(bundle["pipeline"].predict(data[bundle["columns"]]), 0, 100)
        assert np.allclose(direct, data.prediction, atol=1e-6, rtol=0)
        checked += len(data)
    reporting = args.reporting or args.results / "reporting"
    recomputed = _check_metrics(predictions, reporting)
    print(f"{len(predictions)} unique prediction rows verified, {checked} reproduced from fitted models, "
          f"{recomputed} metric rows recomputed from saved predictions")


def _check_metrics(predictions: pd.DataFrame, reporting: Path) -> int:
    """Recompute saved metrics from predictions.csv; every saved row must match."""
    from mheel.metrics import regression_metrics
    from mheel.reporting import matched_subset_metrics

    def rows(frame):
        out = []
        for model, group in frame.groupby("model"):
            out.append({"model": model, "corridor_id": "POOLED_ROWS", **regression_metrics(group.observed, group.prediction)})
            for corridor, sub in group.groupby("corridor_id"):
                out.append({"model": model, "corridor_id": corridor, **regression_metrics(sub.observed, sub.prediction)})
        return out

    expected = {"metrics.csv": rows(predictions), "matched_metrics.csv": matched_subset_metrics(predictions)[0]}
    checked = _check_temporal_skill(predictions, reporting)
    for name, recomputed in expected.items():
        path = reporting / name
        assert path.is_file(), f"missing saved metrics {path}"
        saved = pd.read_csv(path)
        assert len(saved) == len(recomputed), f"{name}: {len(saved)} saved rows, {len(recomputed)} recomputed"
        for row in recomputed:
            match = saved[(saved.model == row["model"]) & (saved.corridor_id == row["corridor_id"])]
            assert len(match) == 1, f"{name}: missing {row['model']} {row['corridor_id']}"
            assert int(match.n.iloc[0]) == row["n"]
            for column in ("mae_pp", "rmse_pp", "r2"):
                value = match[column].iloc[0]
                if row[column] is None:
                    assert pd.isna(value), f"{name}: {column} should be empty"
                else:
                    assert np.isclose(value, row[column], atol=1e-9), f"{name}: {column} differs"
            checked += 1
    return checked


def _check_temporal_skill(predictions: pd.DataFrame, reporting: Path) -> int:
    """Recompute temporal_skill.csv when it was saved (older runs did not write it)."""
    import json
    from mheel.reporting import TEMPORAL_SKILL_FIELDS, temporal_skill_metrics
    path = reporting / "temporal_skill.csv"
    if not path.is_file():
        return 0
    threshold = json.loads((reporting / "report.json").read_text())["large_change_threshold_pp"]
    recomputed = temporal_skill_metrics(predictions, threshold)
    saved = pd.read_csv(path)
    assert len(saved) == len(recomputed), f"temporal_skill.csv: {len(saved)} saved rows, {len(recomputed)} recomputed"
    for row in recomputed:
        match = saved[(saved.model == row["model"]) & (saved.group == row["group"])]
        assert len(match) == 1, f"temporal_skill.csv: missing {row['model']} {row['group']}"
        for column in TEMPORAL_SKILL_FIELDS[2:]:
            value = match[column].iloc[0]
            if row[column] is None:
                assert pd.isna(value), f"temporal_skill.csv: {column} should be empty"
            else:
                assert np.isclose(value, row[column], atol=1e-9), f"temporal_skill.csv: {column} differs"
    return len(recomputed)


if __name__ == "__main__":
    main()
