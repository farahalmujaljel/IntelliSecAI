"""Compare justified sand-mapper candidates on development evidence only.

Each candidate is fitted or thresholded on one development block and checked
on the other (leave-one-block-out), as in scripts/check_sand_development.py.
The pooled setting of each candidate is then frozen in
`frozen_mappers.json`, before any independent assessment label is opened.

Candidates
- existing_rule: provisional_sand_rule defaults (NDVI <= 0.2, brightness >= 0.12, B11 >= 0.08).
- frozen_swir2: (B12 - B04) / (B12 + B04) >= 0.11078448991361847 (existing development comparison).
- logistic: StandardScaler + LogisticRegression on (ndvi, red_swir2), check_sand_development parameters.
- brightness_gap: existing rule with brightness_min raised to the midpoint between the
  brightest non-sand and the darkest sand point of the fitting data. Brightness is the
  mean of B04, B08 and B11, so it can be applied to the archive composites unchanged.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from mheel.imagery import provisional_sand_rule
from mheel.io import sha256, write_csv, write_json
from mheel.reference_validation import confusion

OUT = Path("outputs/review/reference_validation/mapper_diagnostics")
POINTS = OUT / "development_point_features_matched.csv"
from check_sand_development import PARAMETERS as LOGISTIC, THRESHOLD as SWIR2_THRESHOLD
BLOCKS = ("ahsa_salwa-s0050", "batha_haradh-s0154")


def gap_threshold(rows: pd.DataFrame) -> float:
    return float((rows.loc[rows.reference_label == "non_sand", "brightness"].max()
                  + rows.loc[rows.reference_label == "sand", "brightness"].min()) / 2)


def logistic(rows: pd.DataFrame):
    model = make_pipeline(StandardScaler(), LogisticRegression(**LOGISTIC))
    return model.fit(rows[["ndvi", "red_swir2"]].to_numpy(), (rows.reference_label == "sand").to_numpy())


def predict(name: str, setting, rows: pd.DataFrame) -> np.ndarray:
    if name == "existing_rule":
        return provisional_sand_rule(rows.red.to_numpy(), rows.nir.to_numpy(), rows.swir16.to_numpy(),
                                     np.ones(len(rows), bool))["sand"]
    if name == "frozen_swir2":
        return rows.red_swir2.to_numpy() >= SWIR2_THRESHOLD
    if name == "logistic":
        return setting.predict_proba(rows[["ndvi", "red_swir2"]].to_numpy())[:, 1] >= 0.5
    return provisional_sand_rule(rows.red.to_numpy(), rows.nir.to_numpy(), rows.swir16.to_numpy(),
                                 np.ones(len(rows), bool), brightness_min=setting)["sand"]


def fit(name: str, rows: pd.DataFrame):
    return {"logistic": logistic, "brightness_gap": gap_threshold}.get(name, lambda _: None)(rows)


def composite_effect(threshold: float) -> list[dict]:
    rows = []
    for tif in sorted(Path("outputs/satellite/cog_archive_review").glob("ahsa_salwa-s*/2021Q?/*.tif")):
        with rasterio.open(tif) as src:
            red, nir, swir = src.read().astype("float64")
        valid = np.isfinite(red) & np.isfinite(nir) & np.isfinite(swir)
        for name, kwargs in (("existing_rule", {}), ("brightness_gap", {"brightness_min": threshold})):
            sand = provisional_sand_rule(red, nir, swir, valid, **kwargs)["sand"]
            rows.append({"segment_id": tif.parent.parent.name, "quarter": tif.parent.name, "mapper": name,
                         "sand_percent": 100.0 * sand.sum() / valid.sum()})
    return rows


def main():
    points = pd.read_csv(POINTS)
    names = ("existing_rule", "frozen_swir2", "logistic", "brightness_gap")
    predictions, checks = [], []
    for fit_block, check_block in (BLOCKS, BLOCKS[::-1]):
        train, test = points[points.segment_id == fit_block], points[points.segment_id == check_block]
        for name in names:
            setting = fit(name, train)
            guess = np.where(predict(name, setting, test), "sand", "non_sand")
            counts = confusion(test.reference_label.tolist(), guess.tolist())
            checks.append({"fit_block": fit_block, "check_block": check_block, "mapper": name, **counts,
                           "setting": setting if isinstance(setting, float) else None})
            predictions += [{"fit_block": fit_block, "check_block": check_block, "mapper": name,
                             "sample_id": s, "reference_label": r, "prediction": g}
                            for s, r, g in zip(test.sample_id, test.reference_label, guess)]
    pooled_threshold = gap_threshold(points)
    pooled_logistic = logistic(points)
    write_csv(OUT / "candidate_predictions.csv", predictions, list(predictions[0]))
    write_csv(OUT / "candidate_checks.csv", checks, list(checks[0]))
    effect = pd.DataFrame(composite_effect(pooled_threshold))
    write_csv(OUT / "salwa_2021_candidate_buffer_sand.csv", effect.to_dict("records"), list(effect.columns))
    effect_summary = {}
    for name, group in effect.groupby("mapper"):
        wide = group.pivot(index="segment_id", columns="quarter", values="sand_percent")
        change = wide.diff(axis=1).iloc[:, 1:].abs().stack()
        effect_summary[name] = {
            "segment_quarters": len(group), "at_100": int((group.sand_percent >= 100).sum()),
            "at_or_above_95": int((group.sand_percent >= 95).sum()),
            "at_or_below_5": int((group.sand_percent <= 5).sum()),
            "median_percent": float(group.sand_percent.median()),
            "iqr_percent": [float(group.sand_percent.quantile(0.25)), float(group.sand_percent.quantile(0.75))],
            "by_quarter_median": group.groupby("quarter").sand_percent.median().round(3).to_dict(),
            "quarter_change_pp": {"median": float(change.median()), "p90": float(change.quantile(0.9))}}
    frozen = {
        "status": "frozen before any independent assessment label was opened; development evidence only",
        "development_input": str(POINTS), "development_input_sha256": sha256(POINTS),
        "inputs": "BOA reflectance = (DN + BOA_ADD_OFFSET) / 10000 from the exact catalogued L2A product; "
                  "10 m grid snapped to multiples of 10 m in EPSG:32639; nearest-neighbour for 20 m bands; "
                  "valid when SCL in {4,5,6,7} and all bands non-zero",
        "mappers": {
            "existing_rule": {"bands": ["B04", "B08", "B11"], "ndvi_max": 0.2, "brightness_min": 0.12, "swir_min": 0.08},
            "brightness_gap": {"bands": ["B04", "B08", "B11"], "ndvi_max": 0.2, "brightness_min": pooled_threshold,
                               "swir_min": 0.08, "threshold_rule": "midpoint of the pooled development class gap"},
            "frozen_swir2": {"bands": ["B04", "B12"], "feature": "(B12-B04)/(B12+B04)", "threshold": SWIR2_THRESHOLD},
            "logistic": {"bands": ["B04", "B08", "B12"], "features": ["ndvi", "red_swir2"], "parameters": LOGISTIC,
                         "class_threshold": 0.5, "scaler_mean": pooled_logistic[0].mean_.tolist(),
                         "scaler_scale": pooled_logistic[0].scale_.tolist(),
                         "coefficients": pooled_logistic[1].coef_[0].tolist(),
                         "intercept": float(pooled_logistic[1].intercept_[0]),
                         "note": "refit from the same 18 rows; the saved joblib on the first device is the authoritative frozen object"},
        },
        "primary_for_assessment": "brightness_gap",
        "comparators": ["existing_rule", "frozen_swir2", "logistic"],
    }
    write_json(OUT / "frozen_mappers.json", frozen)
    result = {"leave_one_block_out": checks, "pooled_brightness_threshold": pooled_threshold,
              "salwa_2021_composite_effect": effect_summary}
    write_json(OUT / "candidate_summary.json", result)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
