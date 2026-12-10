from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from .io import write_csv, write_json
from .quarters import previous_year_same_quarter

CORE_NUMERIC = ["sand_percent", "sand_lag2", "season_sin", "season_cos"]
WEATHER_NUMERIC = ["weather_wind_mean_ms", "weather_wind_max_ms", "weather_temperature_mean_k", "weather_rainfall_sum_m", "weather_relative_humidity_mean"]
CATEGORICAL = ["corridor_id"]


def _pipeline(model: Any, numeric: list[str]) -> Pipeline:
    preprocess = ColumnTransformer([
        ("numeric", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), numeric),
        ("categorical", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
    ])
    return Pipeline([("preprocess", preprocess), ("model", model)])


def _xgb(seed: int, params: dict[str, Any]) -> XGBRegressor:
    return XGBRegressor(objective="reg:squarederror", random_state=seed, n_jobs=1, verbosity=0, **params)


def run_experiments(panel_path: Path, manifest_path: Path, output: Path, config: dict[str, Any], synthetic: bool = False) -> dict[str, Any]:
    panel = pd.read_csv(panel_path, dtype={"corridor_id": str, "segment_id": str, "issue_quarter": str, "target_quarter": str})
    manifest = pd.read_csv(manifest_path, dtype=str)
    keys = ["corridor_id", "segment_id", "issue_quarter", "target_quarter"]
    data = manifest.merge(panel, on=keys, how="left", validate="many_to_one")
    target = "target_sand_percent"
    required = [target, *CORE_NUMERIC, *WEATHER_NUMERIC]
    matched = data.dropna(subset=required).copy()
    predictions: list[dict[str, Any]] = []
    seasonal_history = {(row.corridor_id, row.segment_id, row.target_quarter): float(row.target_sand_percent) for row in panel.dropna(subset=[target]).itertuples()}
    frozen: dict[str, Any] = {"synthetic": synthetic, "seed": config["seed"], "cohort_rule": f"nonmissing {required}", "folds": {}}
    candidates = [
        {"n_estimators": 80, "max_depth": 2, "learning_rate": 0.05, "subsample": 0.9, "colsample_bytree": 0.9},
        {"n_estimators": 140, "max_depth": 3, "learning_rate": 0.05, "subsample": 0.9, "colsample_bytree": 0.9},
    ]
    for fold in sorted(matched.fold.unique()):
        fold_data = matched[matched.fold == fold]
        train, validation, test = (fold_data[fold_data.role == role] for role in ("train", "validation", "test"))
        if train.empty or validation.empty or test.empty:
            frozen["folds"][fold] = {"status": "ineligible", "counts": {"train": len(train), "validation": len(validation), "test": len(test)}}
            continue
        selected: dict[str, Any] = {}
        specifications = {
            "linear_regression": (CORE_NUMERIC, [None]),
            "xgboost_sand_season": (CORE_NUMERIC, candidates),
            "xgboost_weather": (CORE_NUMERIC + WEATHER_NUMERIC, candidates),
        }
        fitted = {}
        for name, (features, settings) in specifications.items():
            best_score, best_params, best_model = float("inf"), None, None
            for params in settings:
                estimator = LinearRegression() if params is None else _xgb(config["seed"], params)
                model = _pipeline(estimator, features)
                model.fit(train[features + CATEGORICAL], train[target])
                score = mean_absolute_error(validation[target], model.predict(validation[features + CATEGORICAL]))
                if score < best_score:
                    best_score, best_params, best_model = score, params, model
            # Freeze selection using validation, then refit on train+validation before opening test.
            development = pd.concat([train, validation], ignore_index=True)
            estimator = LinearRegression() if best_params is None else _xgb(config["seed"], best_params)
            final_model = _pipeline(estimator, features)
            final_model.fit(development[features + CATEGORICAL], development[target])
            fitted[name] = (final_model, features)
            selected[name] = {"validation_mae_pp": best_score, "parameters": best_params or {"estimator": "ordinary_least_squares"}, "features": features}
        frozen["folds"][fold] = {"status": "frozen", "counts": {"train": len(train), "validation": len(validation), "test": len(test)}, "selected": selected}
        for name, (model, features) in fitted.items():
            values = np.clip(model.predict(test[features + CATEGORICAL]), 0, 100)
            for row, prediction in zip(test.to_dict("records"), values, strict=True):
                predictions.append(_prediction(row, name, float(prediction)))
        for row in test.to_dict("records"):
            predictions.append(_prediction(row, "persistence", float(row["sand_percent"])))
            seasonal_quarter = previous_year_same_quarter(row["target_quarter"])
            seasonal_value = seasonal_history.get((row["corridor_id"], row["segment_id"], seasonal_quarter))
            if seasonal_value is not None and seasonal_quarter <= row["issue_quarter"]:
                predictions.append(_prediction(row, "seasonal_naive", seasonal_value))
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "frozen_run_manifest.json", frozen)
    fields = ["data_status", "fold", "corridor_id", "segment_id", "issue_quarter", "target_quarter", "sand_percent", "observed", "observed_change_pp", "model", "prediction", "error", "absolute_error", "valid_coverage", "provenance_id"]
    write_csv(output / "predictions.csv", predictions, fields)
    report = {"synthetic": synthetic, "matched_row_count": len(matched), "prediction_count": len(predictions), "eligible_folds": sum(v["status"] == "frozen" for v in frozen["folds"].values())}
    write_json(output / "experiment_report.json", report)
    return report


def _prediction(row: dict[str, Any], model: str, prediction: float) -> dict[str, Any]:
    observed = float(row["target_sand_percent"])
    current = float(row["sand_percent"])
    error = prediction - observed
    return {
        "data_status": row.get("data_status", "research"), "fold": row["fold"], "corridor_id": row["corridor_id"],
        "segment_id": row["segment_id"], "issue_quarter": row["issue_quarter"], "target_quarter": row["target_quarter"],
        "sand_percent": current, "observed": observed, "observed_change_pp": observed - current,
        "model": model, "prediction": prediction, "error": error, "absolute_error": abs(error),
        "valid_coverage": row.get("valid_coverage", ""), "provenance_id": row.get("provenance_id", ""),
    }

