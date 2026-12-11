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
    print(f"{len(predictions)} unique prediction rows verified, {checked} reproduced from fitted models")


if __name__ == "__main__":
    main()
