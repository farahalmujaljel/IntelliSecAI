"""Evaluate the frozen sand mappers on a frozen reference label set.

    .venv/bin/python scripts/evaluate_frozen_mappers.py                  # technical labels (Claude, single annotator)
    .venv/bin/python scripts/evaluate_frozen_mappers.py --labels human   # after check_human_review.py finalize

Checks the frozen mapper record against its registered SHA-256 and the label
files against their freeze record, applies each mapper unchanged through
scripts/score_frozen_mappers.py, and reports for all cells, each road, each
site and each surface type: confusion counts, accuracy, balanced accuracy,
sand precision/recall/specificity, F1, IoU and Dice, plus site-resampled
intervals, leave-one-site-out sensitivity and intra-site correlation.
A new candidate is evaluated by passing its own frozen record with --mappers
and --expect-sha. Nothing is fitted or tuned here.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.mapper_evaluation import (counts, design_effect, leave_one_site_out, metrics,  # noqa: E402
                                     normalise, site_bootstrap)
from mheel.reference_validation import spectral_features  # noqa: E402

BASE = ROOT / "outputs/review/reference_validation"
FROZEN = BASE / "mapper_diagnostics/frozen_mappers.json"
FROZEN_SHA = "773a736deac0e62b5fba0dbfcad6a345705048a65608ef3f72a9a873ee1300c1"
spec = importlib.util.spec_from_file_location("score_frozen_mappers", ROOT / "scripts/score_frozen_mappers.py")
scorer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scorer)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def technical_surface(rationale: str, label: str) -> str:
    text = rationale.lower()
    if label == "sand":
        return "sand_with_sparse_shrubs" if "shrub" in text else "aeolian_sand"
    if any(w in text for w in ("asphalt", "paved", "roof", "yard", "parking")):
        return "built_or_paved"
    if "gravel" in text:
        return "gravel"
    return "other_non_sand"


def technical_labels() -> pd.DataFrame:
    freeze = json.loads((BASE / "blind_labels_freeze.json").read_text())
    frames = []
    for site, record in freeze["sites"].items():
        path = BASE / "sites" / site / "blind_labels.csv"
        if sha(path) != record["blind_labels_sha256"]:
            raise SystemExit(f"{site}: labels changed after the freeze")
        frame = pd.read_csv(path)
        frame = frame[frame.binary_label != "uncertain"].copy()
        frame["site"] = site
        frame["reference"] = frame.binary_label.map(normalise)
        frame["surface"] = [technical_surface(r, l) for r, l in zip(frame.rationale, frame.reference)]
        frames.append(frame[["site", "cell_id", "row", "col", "reference", "surface"]])
    return pd.concat(frames, ignore_index=True)


def human_labels() -> pd.DataFrame:
    final = BASE / "human_review/results/human_labels_final.csv"
    if not final.is_file():
        raise SystemExit("no final human labels: run scripts/check_human_review.py finalize first")
    human = pd.read_csv(final, dtype=str)
    key = pd.read_csv(BASE / "human_review/sealed/key.csv", dtype=str)[["reference_id", "technical_cell_id"]]
    sheets = pd.read_csv(BASE / "human_review/reviewer/cells.csv", dtype=str)[["reference_id"]]
    merged = human.merge(key, on="reference_id").merge(sheets, on="reference_id")
    merged = merged[merged.human_label.map(normalise).isin(["sand", "non-sand"])].copy()
    cells = pd.concat([pd.read_csv(p).assign(site=p.parent.name) for p in BASE.glob("sites/*/candidate_cells.csv")])
    merged = merged.merge(cells, left_on="technical_cell_id", right_on="cell_id")
    merged["reference"] = merged.human_label.map(normalise)
    surface = "surface_type" if "surface_type" in merged else None
    merged["surface"] = merged[surface] if surface else merged.reference
    return merged[["site", "cell_id", "row", "col", "reference", "surface"]]


def predict(labels: pd.DataFrame, frozen: dict) -> pd.DataFrame:
    rows = []
    for site, group in labels.groupby("site"):
        with np.load(BASE / "sites" / site / "sentinel.npz") as data:
            arrays = {k: data[k][group.row.to_numpy(), group.col.to_numpy()]
                      for k in ("blue", "green", "red", "nir", "swir16", "swir22", "valid")}
        if not arrays["valid"].all():
            raise SystemExit(f"{site}: a labelled cell has no valid observation")
        features = spectral_features(arrays)
        for name, setting in frozen["mappers"].items():
            guess = scorer.predict(name, setting, arrays)
            for (_, cell), g, b, n, s, r in zip(group.iterrows(), guess, features["brightness"], features["ndvi"],
                                                features["swir16"], features["red_swir2"]):
                rows.append({"site": site, "road": site.split("-")[0], "cell_id": cell.cell_id,
                             "reference": cell.reference, "surface": cell.surface, "mapper": name,
                             "prediction": "sand" if g else "non-sand", "brightness": float(b),
                             "ndvi": float(n), "swir16": float(s), "red_swir2": float(r)})
    return pd.DataFrame(rows)


def summarise(frame: pd.DataFrame) -> dict:
    def block(g):
        return metrics(counts(g.reference, g.prediction))
    out = {"all": block(frame),
           "by_road": {k: block(g) for k, g in frame.groupby("road")},
           "by_site": {k: block(g) for k, g in frame.groupby("site")},
           "by_surface": {k: {**counts(g.reference, g.prediction), "n": len(g)} for k, g in frame.groupby("surface")},
           "site_bootstrap_95": site_bootstrap(frame),
           "leave_one_site_out": leave_one_site_out(frame),
           "intra_site_correlation_of_errors": design_effect(frame, frame.reference != frame.prediction)}
    return out


def errors(frame: pd.DataFrame, setting: dict) -> tuple[pd.DataFrame, dict]:
    threshold = setting["brightness_min"]
    frame = frame.assign(brightness_minus_threshold=frame.brightness - threshold,
                         outcome=np.where(frame.reference == frame.prediction, "correct",
                                          np.where(frame.prediction == "sand", "false_sand", "missed_sand")))
    summary = {}
    for (site, ref), g in frame.groupby(["site", "reference"]):
        if (g.outcome == "correct").all():
            continue
        summary[f"{site}:{ref}"] = {
            outcome: {"n": len(h), **{f"{col}_median": float(h[col].median())
                                      for col in ("brightness", "brightness_minus_threshold", "ndvi", "swir16", "red_swir2")},
                      "brightness_range": [float(h.brightness.min()), float(h.brightness.max())]}
            for outcome, h in g.groupby("outcome")}
    return frame[frame.outcome != "correct"], summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labels", choices=["technical", "human"], default="technical")
    ap.add_argument("--mappers", default=str(FROZEN))
    ap.add_argument("--expect-sha", default=FROZEN_SHA)
    ap.add_argument("--primary", default="brightness_gap")
    a = ap.parse_args()
    mappers = Path(a.mappers)
    if sha(mappers) != a.expect_sha:
        raise SystemExit(f"{mappers} does not match its registered SHA-256; refusing to evaluate")
    frozen = json.loads(mappers.read_text())
    labels = technical_labels() if a.labels == "technical" else human_labels()
    frame = predict(labels, frozen)
    out = BASE / "mapper_evaluation" / a.labels
    out.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / "cell_predictions.csv", index=False)
    result = {"label_set": a.labels,
              "label_status": ("technical labels from one annotator (Claude); not human-approved"
                               if a.labels == "technical" else "final adjudicated human labels"),
              "mappers_file": str(mappers.relative_to(ROOT)), "mappers_sha256": a.expect_sha,
              "independent_sites": int(frame.site.nunique()), "labelled_cells": int(frame.cell_id.nunique()),
              "scope": ("targeted diagnostic: sites chosen for landmarks, not a probability sample; "
                        "metrics describe these cells only and are provisional"),
              "mappers": {name: summarise(g) for name, g in frame.groupby("mapper")}}
    (out / "metrics.json").write_text(json.dumps(result, indent=2) + "\n")
    table = []
    for name, res in result["mappers"].items():
        for level, key in [("all", None)] + [("road", k) for k in res["by_road"]] + [("site", k) for k in res["by_site"]]:
            m = res["all"] if level == "all" else res[f"by_{level}"][key]
            table.append({"mapper": name, "level": level, "group": key or "all",
                          **{k: m[k] for k in ("n", "sand", "non_sand", "tp", "fp", "tn", "fn", "accuracy",
                                               "balanced_accuracy", "sand_precision", "sand_recall",
                                               "sand_specificity", "f1_sand", "iou_sand", "dice_sand")}})
    pd.DataFrame(table).to_csv(out / "metrics_table.csv", index=False)
    if a.primary in frozen["mappers"] and "brightness_min" in frozen["mappers"][a.primary]:
        cells, summary = errors(frame[frame.mapper == a.primary], frozen["mappers"][a.primary])
        cells.to_csv(out / f"{a.primary}_error_cells.csv", index=False)
        (out / f"{a.primary}_error_summary.json").write_text(json.dumps(
            {"threshold": frozen["mappers"][a.primary]["brightness_min"], "groups": summary,
             "note": "descriptive only; these labels must not be used to retune the threshold"}, indent=2) + "\n")
    for name, res in result["mappers"].items():
        m = res["all"]
        print(f"{name:16s} tp/fp/tn/fn {m['tp']}/{m['fp']}/{m['tn']}/{m['fn']}  acc {m['accuracy']:.3f}  "
              f"bal {m['balanced_accuracy']:.3f}  recall {m['sand_recall']:.3f}  spec {m['sand_specificity']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
