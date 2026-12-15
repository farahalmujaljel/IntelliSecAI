"""Score the frozen sand mappers on the frozen blind reference labels.

Verifies the label freeze checksums and the frozen mapper record, applies each
mapper unchanged to the exact Sentinel-2 cell values, and reports confusion
counts by road, site and class. Nothing is refitted or tuned here.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from mheel.imagery import provisional_sand_rule
from mheel.io import sha256, write_csv, write_json
from mheel.reference_validation import confusion, spectral_features

BASE = Path("outputs/review/reference_validation")
FROZEN = BASE / "mapper_diagnostics/frozen_mappers.json"


def predict(name: str, setting: dict, a: dict) -> np.ndarray:
    ones = np.ones(a["red"].shape, bool)
    if name in ("existing_rule", "brightness_gap"):
        return provisional_sand_rule(a["red"], a["nir"], a["swir16"], ones, ndvi_max=setting["ndvi_max"],
                                     brightness_min=setting["brightness_min"], swir_min=setting["swir_min"])["sand"]
    features = spectral_features(a)
    if name == "frozen_swir2":
        return features["red_swir2"] >= setting["threshold"]
    x = np.column_stack([features["ndvi"], features["red_swir2"]])
    z = (x - np.array(setting["scaler_mean"])) / np.array(setting["scaler_scale"])
    probability = 1 / (1 + np.exp(-(z @ np.array(setting["coefficients"]) + setting["intercept"])))
    return probability >= setting["class_threshold"]


def main():
    freeze = json.loads((BASE / "blind_labels_freeze.json").read_text())
    frozen = json.loads(FROZEN.read_text())
    rows = []
    for site, record in freeze["sites"].items():
        labels_path = BASE / "sites" / site / "blind_labels.csv"
        if sha256(labels_path) != record["blind_labels_sha256"]:
            raise ValueError(f"{site} labels changed after the freeze")
        labels = pd.read_csv(labels_path)
        labels = labels[labels.binary_label != "uncertain"]
        with np.load(BASE / "sites" / site / "sentinel.npz") as data:
            arrays = {key: data[key][labels.row.to_numpy(), labels.col.to_numpy()]
                      for key in ("blue", "green", "red", "nir", "swir16", "swir22", "valid")}
        if not arrays["valid"].all():
            raise ValueError(f"{site} has labelled cells without a valid observation")
        for name, setting in frozen["mappers"].items():
            guess = predict(name, setting, arrays)
            for (_, cell), g in zip(labels.iterrows(), guess):
                rows.append({"site": site, "road": site.split("-")[0], "cell_id": cell.cell_id, "label": cell.label,
                             "reference": cell.binary_label, "mapper": name, "prediction": "sand" if g else "non_sand"})
    frame = pd.DataFrame(rows)
    write_csv(BASE / "independent_predictions.csv", frame.to_dict("records"), list(frame.columns))
    summary = {"labels_freeze": freeze["frozen_utc"], "frozen_mappers_sha256": sha256(FROZEN),
               "primary": frozen["primary_for_assessment"], "results": {}}
    for name, group in frame.groupby("mapper"):
        entry = {"all": confusion(group.reference.tolist(), group.prediction.tolist())}
        for road, sub in group.groupby("road"):
            entry[road] = confusion(sub.reference.tolist(), sub.prediction.tolist())
        entry["by_site"] = {site: confusion(sub.reference.tolist(), sub.prediction.tolist())
                            for site, sub in group.groupby("site")}
        entry["false_sand_by_surface"] = group[(group.reference == "non_sand") & (group.prediction == "sand")].label.value_counts().to_dict()
        entry["non_sand_by_surface"] = group[group.reference == "non_sand"].label.value_counts().to_dict()
        summary["results"][name] = entry
    write_json(BASE / "independent_metrics.json", summary)
    for name, entry in summary["results"].items():
        a = entry["all"]
        print(f"{name:15s} all tp{a['tp']} fp{a['fp']} tn{a['tn']} fn{a['fn']} | "
              + " | ".join(f"{road} {c['tp']}/{c['fp']}/{c['tn']}/{c['fn']}" for road, c in entry.items()
                           if road in ("ahsa_salwa", "batha_haradh"))
              + f" | false sand {entry['false_sand_by_surface']}")


if __name__ == "__main__":
    main()
