"""Run fixed, development-only spatial checks and fit one exploratory model."""
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from mheel.io import read_csv, sha256, write_csv, write_json


BASE = Path("outputs/review/sand_mapping_cross_corridor_followup")
FEATURES = ("ndvi", "ndsi")
THRESHOLD = 0.11078448991361847
BLOCKS = ("ahsa_salwa-s0050", "batha_haradh-s0154")
PARAMETERS = dict(alpha=1.0, l1_ratio=0.0, solver="lbfgs", max_iter=1000)


def fit(rows):
    model = make_pipeline(StandardScaler(), LogisticRegression(**PARAMETERS))
    model.fit(predictors(rows), [r["reference_label"] == "sand" for r in rows])
    return model


def predictors(rows):
    return np.array([[float(r[f]) for f in FEATURES] for r in rows])


def support(rows):
    return {label: sum(r["reference_label"] == label for r in rows) for label in ("sand", "non_sand")}


def main():
    path = BASE / "batha_s0154_development_import/confirmed_development.csv"
    rows = read_csv(path)
    assert len(rows) == len({r["sample_id"] for r in rows}) == 18
    assert {r["spatial_block"] for r in rows} == set(BLOCKS)
    assert {r["reference_label"] for r in rows} == {"sand", "non_sand"}
    out = BASE / "exploratory_logistic"
    predictions, settings = [], []
    for fit_block, check_block in (BLOCKS, BLOCKS[::-1]):
        train = [r for r in rows if r["spatial_block"] == fit_block]
        test = [r for r in rows if r["spatial_block"] == check_block]
        model = fit(train)
        scores = model.predict_proba(predictors(test))[:, 1]
        rules = {"logistic": scores >= 0.5,
                 "existing_rule": [r["provisional_sand"] == "True" for r in test],
                 "frozen_swir2": [float(r["ndsi"]) >= THRESHOLD for r in test]}
        metrics = {}
        for name, pred in rules.items():
            counts = dict(tp=0, fp=0, tn=0, fn=0)
            failures = []
            for row, positive, probability in zip(test, pred, scores, strict=True):
                sand = row["reference_label"] == "sand"
                kind = ("t" if sand == bool(positive) else "f") + ("p" if positive else "n")
                counts[kind] += 1
                if kind in {"fp", "fn"}:
                    failures.append(dict(sample_id=row["sample_id"], error=kind))
                predictions.append(dict(train_block=fit_block, check_block=check_block, model=name,
                                        sample_id=row["sample_id"], reference_label=row["reference_label"],
                                        prediction="sand" if positive else "non_sand", outcome=kind,
                                        sand_probability=float(probability) if name == "logistic" else "",
                                        ndvi=row["ndvi"], ndsi=row["ndsi"]))
            metrics[name] = dict(**counts, failures=failures)
        scale, regression = model.steps[0][1], model.steps[1][1]
        settings.append(dict(train_block=fit_block, check_block=check_block,
                             train_support=support(train), check_support=support(test), metrics=metrics,
                             training_mean=scale.mean_.tolist(), training_scale=scale.scale_.tolist(),
                             standardized_coefficients=regression.coef_[0].tolist(),
                             intercept=float(regression.intercept_[0])))
    write_csv(out / "predictions.csv", predictions, list(predictions[0]))
    pooled = fit(rows)
    joblib.dump(pooled, out / "exploratory_development_model.joblib")
    write_json(out / "run.json", dict(command=".venv/bin/python scripts/check_sand_development.py",
               features=FEATURES, parameters=PARAMETERS, class_threshold=0.5, frozen_swir2_threshold=THRESHOLD,
               input_sha256=sha256(path), checks=settings, pooled_fit_support=support(rows),
               pooled_model_sha256=sha256(out / "exploratory_development_model.joblib"),
               status="exploratory development diagnostics", uncertain_rows_used=0, final_holdout_scored=False))


if __name__ == "__main__":
    main()
