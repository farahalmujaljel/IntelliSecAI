from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd

from .io import atomic_text, write_csv, write_json
from .metrics import regression_metrics


def build_reports(predictions_path: Path, output: Path, large_change_threshold: float, synthetic: bool = False) -> dict[str, Any]:
    frame = pd.read_csv(predictions_path)
    if frame.empty:
        raise ValueError("predictions file is empty")
    metrics = []
    for model, group in frame.groupby("model"):
        pooled = regression_metrics(group.observed, group.prediction)
        metrics.append({"model": model, "corridor_id": "POOLED_ROWS", **pooled})
        for corridor, corridor_group in group.groupby("corridor_id"):
            metrics.append({"model": model, "corridor_id": corridor, **regression_metrics(corridor_group.observed, corridor_group.prediction)})
    output.mkdir(parents=True, exist_ok=True)
    metric_fields = ["model", "corridor_id", "n", "mae_pp", "rmse_pp", "r2"]
    write_csv(output / "metrics.csv", metrics, metric_fields)
    matched_metrics, matched_rows = matched_subset_metrics(frame)
    write_csv(output / "matched_metrics.csv", matched_metrics, metric_fields)
    pivot = frame.pivot_table(index=["fold", "corridor_id", "segment_id", "issue_quarter", "target_quarter", "observed"], columns="model", values="prediction").reset_index()
    if {"xgboost_sand_season", "xgboost_weather"}.issubset(pivot.columns):
        pivot["abs_error_no_weather"] = (pivot.xgboost_sand_season - pivot.observed).abs()
        pivot["abs_error_weather"] = (pivot.xgboost_weather - pivot.observed).abs()
        pivot["weather_mae_improvement_pp"] = pivot.abs_error_no_weather - pivot.abs_error_weather
        write_csv(output / "weather_ablation_rows.csv", pivot.to_dict("records"), list(pivot.columns))
    errors = frame.sort_values("absolute_error", ascending=False).head(50).copy()
    write_csv(output / "high_error_cases.csv", errors.to_dict("records"), list(errors.columns))
    ablation = {}
    if {"xgboost_sand_season", "xgboost_weather"}.issubset(set(frame.model)):
        overall = frame[frame.model.isin(["xgboost_sand_season", "xgboost_weather"])].groupby("model").absolute_error.mean()
        ablation["pooled_weather_minus_no_weather_mae_pp"] = float(overall["xgboost_weather"] - overall["xgboost_sand_season"])
        ablation["by_corridor_weather_minus_no_weather_mae_pp"] = {}
        for corridor, group in frame[frame.model.isin(["xgboost_sand_season", "xgboost_weather"])].groupby("corridor_id"):
            values = group.groupby("model").absolute_error.mean()
            ablation["by_corridor_weather_minus_no_weather_mae_pp"][corridor] = float(values["xgboost_weather"] - values["xgboost_sand_season"])
    large = frame[frame.observed_change_pp.abs() >= large_change_threshold]
    summary = {"synthetic": synthetic, "pooling": "Each eligible test row receives equal weight.", "large_change_threshold_pp": large_change_threshold, "large_change_prediction_rows": len(large), "metrics_rows": len(metrics), "high_error_rows": len(errors), "weather_ablation": ablation,
               "matched_subset": {"rule": "test rows with a prediction from every model, seasonal naive included", "rows": matched_rows}}
    write_json(output / "report.json", summary)
    _figure(frame, output / "absolute_error_by_model.png", synthetic)
    header = "| model | corridor | n | MAE pp | RMSE pp | R² |\n|---|---|---:|---:|---:|---:|\n"
    lines = []
    for row in metrics:
        r2 = "" if row["r2"] is None else f"{row['r2']:.3f}"
        lines.append(f"| {row['model']} | {row['corridor_id']} | {row['n']} | {row['mae_pp']:.3f} | {row['rmse_pp']:.3f} | {r2} |\n")
    body = "".join(lines)
    atomic_text(output / "metrics_table.md", header + body)
    return summary


PREDICTION_KEYS = ["fold", "corridor_id", "segment_id", "issue_quarter", "target_quarter"]


def matched_subset_metrics(frame: pd.DataFrame) -> tuple[list[dict[str, Any]], int]:
    """Score every model on the same rows: those that every model predicted.

    Seasonal naive only exists where the same quarter one year earlier was
    observed by the issue cutoff, so its own-row metrics are not comparable.
    """
    models = set(frame.model)
    counts = frame.groupby(PREDICTION_KEYS).model.nunique()
    keys = counts[counts == len(models)].index
    matched = frame.set_index(PREDICTION_KEYS).loc[keys].reset_index() if len(keys) else frame.iloc[0:0]
    rows: list[dict[str, Any]] = []
    for model, group in matched.groupby("model"):
        rows.append({"model": model, "corridor_id": "POOLED_ROWS", **regression_metrics(group.observed, group.prediction)})
        for corridor, corridor_group in group.groupby("corridor_id"):
            rows.append({"model": model, "corridor_id": corridor, **regression_metrics(corridor_group.observed, corridor_group.prediction)})
    return rows, len(keys)


def _figure(frame: pd.DataFrame, path: Path, synthetic: bool) -> None:
    os.environ.setdefault("MPLCONFIGDIR", str(path.parent / ".matplotlib"))
    import matplotlib.pyplot as plt

    ordered = frame.groupby("model").absolute_error.mean().sort_values()
    fig, axis = plt.subplots(figsize=(8, 4.5))
    ordered.plot.bar(ax=axis, color="#c99032")
    axis.set_ylabel("Mean absolute error (percentage points)")
    axis.set_xlabel("")
    axis.set_title(("SYNTHETIC FIXTURE — " if synthetic else "") + "Forecast error by model")
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)

