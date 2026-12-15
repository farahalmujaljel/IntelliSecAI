from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np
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
    skill = temporal_skill_metrics(frame, large_change_threshold)
    write_csv(output / "temporal_skill.csv", skill, TEMPORAL_SKILL_FIELDS)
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
TEMPORAL_SKILL_FIELDS = ["model", "group", "n", "mae_pp", "persistence_mae_pp", "mae_skill_vs_persistence",
                         "change_r2", "within_segment_r2", "large_change_n", "large_change_direction_accuracy"]


def temporal_skill_metrics(frame: pd.DataFrame, large_change_threshold: float) -> list[dict[str, Any]]:
    """Skill at forecasting change, on rows every model predicted.

    Level metrics are dominated by persistent differences between segments, so
    a model can reach a high R-squared while forecasting no change at all.
    These measures remove that: skill relative to persistence, R-squared of the
    predicted change (prediction - issue value) against the observed change,
    R-squared after removing each segment's mean observed value, and the share
    of large observed changes whose sign is forecast correctly. Rows are
    grouped pooled and by target calendar quarter (season).
    """
    common = frame.groupby(PREDICTION_KEYS).model.nunique()
    full = common[common == frame.model.nunique()].index
    data = frame.set_index(PREDICTION_KEYS).loc[full].reset_index()
    if data.empty or "persistence" not in set(data.model):
        return []
    data["season"] = "Q" + data.target_quarter.str[-1]
    persistence = data[data.model == "persistence"].set_index(PREDICTION_KEYS).absolute_error
    out = []
    for (model, group), rows in [((m, "POOLED_ROWS"), g) for m, g in data.groupby("model")] + \
            [((m, s), g) for (m, s), g in data.groupby(["model", "season"])]:
        obs_change = rows.observed - rows.sand_percent
        pred_change = rows.prediction - rows.sand_percent
        seg_mean = rows.groupby(["corridor_id", "segment_id"])["observed"].transform("mean")
        mae = float(rows.absolute_error.mean())
        p_mae = float(persistence.loc[rows.set_index(PREDICTION_KEYS).index].mean())
        large = rows[obs_change.abs() >= large_change_threshold]
        lchange = (large.observed - large.sand_percent)
        out.append({"model": model, "group": group, "n": len(rows), "mae_pp": mae, "persistence_mae_pp": p_mae,
                    "mae_skill_vs_persistence": (1 - mae / p_mae) if p_mae else None,
                    "change_r2": _r2(obs_change, pred_change),
                    "within_segment_r2": _r2(rows.observed - seg_mean, rows.prediction - seg_mean),
                    "large_change_n": len(large),
                    "large_change_direction_accuracy": float((np.sign(large.prediction - large.sand_percent)
                                                              == np.sign(lchange)).mean()) if len(large) else None})
    return out


def _r2(observed: pd.Series, predicted: pd.Series) -> float | None:
    total = float(((observed - observed.mean()) ** 2).sum())
    if len(observed) < 2 or total == 0:
        return None
    return 1 - float(((observed - predicted) ** 2).sum()) / total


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

