"""Accuracy measures for binary sand mappers on reference cells.

Cells within a site are spatially dependent, so the site, not the cell, is the
unit of resampling for uncertainty. With few sites the intervals are coarse and
can be undefined; that is reported rather than hidden.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def normalise(label: str) -> str:
    text = str(label).strip().lower().replace("_", "-")
    return {"nonsand": "non-sand"}.get(text, text)


def counts(reference, prediction, positive: str = "sand") -> dict:
    ref = np.array([normalise(x) for x in reference])
    pred = np.array([normalise(x) for x in prediction])
    pos = normalise(positive)
    return {"tp": int(((ref == pos) & (pred == pos)).sum()), "fp": int(((ref != pos) & (pred == pos)).sum()),
            "tn": int(((ref != pos) & (pred != pos)).sum()), "fn": int(((ref == pos) & (pred != pos)).sum())}


def _ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def metrics(c: dict) -> dict:
    tp, fp, tn, fn = c["tp"], c["fp"], c["tn"], c["fn"]
    n = tp + fp + tn + fn
    recall = _ratio(tp, tp + fn)
    specificity = _ratio(tn, tn + fp)
    precision = _ratio(tp, tp + fp)
    return {
        **c, "n": n, "sand": tp + fn, "non_sand": tn + fp,
        "accuracy": _ratio(tp + tn, n),
        "balanced_accuracy": (recall + specificity) / 2 if recall is not None and specificity is not None else None,
        "sand_precision": precision,
        "sand_recall": recall,
        "sand_specificity": specificity,
        "non_sand_precision": _ratio(tn, tn + fn),
        "f1_sand": _ratio(2 * tp, 2 * tp + fp + fn),
        "iou_sand": _ratio(tp, tp + fp + fn),
        "dice_sand": _ratio(2 * tp, 2 * tp + fp + fn),
        "iou_non_sand": _ratio(tn, tn + fn + fp),
    }


def site_bootstrap(frame: pd.DataFrame, *, site: str = "site", reference: str = "reference",
                   prediction: str = "prediction", draws: int = 2000, seed: int = 0,
                   keys=("accuracy", "balanced_accuracy", "sand_recall", "sand_specificity", "f1_sand")) -> dict:
    """Percentile intervals from resampling whole sites with replacement.

    Returns, per metric, the 2.5/50/97.5 percentiles over draws where the
    metric is defined and the share of draws where it was undefined (for
    example a draw with no non-sand cell has no specificity).
    """
    rng = np.random.default_rng(seed)
    groups = {s: counts(g[reference], g[prediction]) for s, g in frame.groupby(site)}
    names = list(groups)
    values = {k: [] for k in keys}
    undefined = {k: 0 for k in keys}
    for _ in range(draws):
        pick = rng.choice(len(names), size=len(names), replace=True)
        total = {"tp": 0, "fp": 0, "tn": 0, "fn": 0}
        for i in pick:
            for k in total:
                total[k] += groups[names[i]][k]
        m = metrics(total)
        for k in keys:
            if m[k] is None:
                undefined[k] += 1
            else:
                values[k].append(m[k])
    out = {"sites": len(names), "draws": draws, "seed": seed}
    for k in keys:
        v = np.array(values[k])
        out[k] = {"p2.5": float(np.percentile(v, 2.5)) if len(v) else None,
                  "p50": float(np.percentile(v, 50)) if len(v) else None,
                  "p97.5": float(np.percentile(v, 97.5)) if len(v) else None,
                  "undefined_share": undefined[k] / draws}
    return out


def leave_one_site_out(frame: pd.DataFrame, *, site: str = "site", reference: str = "reference",
                       prediction: str = "prediction") -> dict:
    """Metrics recomputed with each site removed, to show how much one site drives the result."""
    out = {}
    for s in sorted(frame[site].unique()):
        rest = frame[frame[site] != s]
        m = metrics(counts(rest[reference], rest[prediction]))
        out[s] = {k: m[k] for k in ("n", "tp", "fp", "tn", "fn", "accuracy", "balanced_accuracy",
                                    "sand_recall", "sand_specificity")}
    return out


def design_effect(frame: pd.DataFrame, value: pd.Series, *, site: str = "site") -> dict:
    """Intra-site correlation of a 0/1 outcome (one-way ANOVA estimator) and Kish design effect."""
    data = pd.DataFrame({"site": frame[site].to_numpy(), "y": value.astype(float).to_numpy()})
    groups = data.groupby("site").y
    k = groups.ngroups
    n = len(data)
    sizes = groups.size().to_numpy()
    if k < 2 or n <= k:
        return {"sites": k, "cells": n, "icc": None, "design_effect": None, "effective_n": None}
    grand = data.y.mean()
    msb = (sizes * (groups.mean().to_numpy() - grand) ** 2).sum() / (k - 1)
    msw = ((data.y - groups.transform("mean")) ** 2).sum() / (n - k)
    n0 = (n - (sizes ** 2).sum() / n) / (k - 1)
    denom = msb + (n0 - 1) * msw
    icc = (msb - msw) / denom if denom > 0 else None
    mean_size = n / k
    deff = 1 + (mean_size - 1) * icc if icc is not None else None
    return {"sites": k, "cells": n, "mean_cells_per_site": mean_size, "icc": icc,
            "design_effect": deff, "effective_n": n / deff if deff and deff > 0 else None}


def weighted_accuracy(frame: pd.DataFrame, *, weight: str = "weight", cluster: str = "segment_id",
                      reference: str = "reference", prediction: str = "prediction") -> dict:
    """Horvitz-Thompson accuracy for a probability sample with segments as clusters.

    ``weight`` is 1 / inclusion probability. Returns the weighted overall
    accuracy, sand recall and specificity, with a with-replacement
    cluster-robust standard error for overall accuracy (ratio estimator,
    linearised).
    """
    data = frame.assign(_w=frame[weight].astype(float),
                        _ok=(frame[reference].map(normalise) == frame[prediction].map(normalise)).astype(float),
                        _sand=(frame[reference].map(normalise) == "sand").astype(float),
                        _psand=(frame[prediction].map(normalise) == "sand").astype(float))
    total = data._w.sum()
    oa = float((data._w * data._ok).sum() / total)
    sand_w = (data._w * data._sand).sum()
    non_w = (data._w * (1 - data._sand)).sum()
    recall = float((data._w * data._sand * data._psand).sum() / sand_w) if sand_w else None
    spec = float((data._w * (1 - data._sand) * (1 - data._psand)).sum() / non_w) if non_w else None
    z = data.assign(_r=data._w * (data._ok - oa)).groupby(cluster)._r.sum()
    m = len(z)
    se = float(np.sqrt(m / (m - 1) * (z ** 2).sum()) / total) if m > 1 else None
    return {"clusters": m, "cells": len(data), "overall_accuracy": oa, "overall_accuracy_se": se,
            "sand_recall": recall, "sand_specificity": spec}
