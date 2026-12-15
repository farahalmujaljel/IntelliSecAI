import pandas as pd
import pytest

from mheel.mapper_evaluation import counts, design_effect, leave_one_site_out, metrics, normalise, site_bootstrap


def test_metrics_from_known_confusion():
    m = metrics({"tp": 110, "fp": 9, "tn": 57, "fn": 9})
    assert m["n"] == 185 and m["sand"] == 119 and m["non_sand"] == 66
    assert m["accuracy"] == pytest.approx(167 / 185)
    assert m["sand_recall"] == pytest.approx(110 / 119)
    assert m["sand_specificity"] == pytest.approx(57 / 66)
    assert m["balanced_accuracy"] == pytest.approx((110 / 119 + 57 / 66) / 2)
    assert m["sand_precision"] == pytest.approx(110 / 119)
    assert m["iou_sand"] == pytest.approx(110 / 128)
    assert m["f1_sand"] == m["dice_sand"] == pytest.approx(220 / 238)


def test_undefined_metrics_are_none():
    m = metrics({"tp": 5, "fp": 3, "tn": 0, "fn": 0})
    assert m["sand_specificity"] == 0 and m["sand_recall"] == 1
    m = metrics({"tp": 5, "fp": 0, "tn": 0, "fn": 0})
    assert m["sand_specificity"] is None and m["balanced_accuracy"] is None


def test_counts_normalise_label_spellings():
    assert normalise("non_sand") == normalise("Non-Sand") == "non-sand"
    assert counts(["sand", "non_sand", "non-sand"], ["sand", "sand", "non_sand"]) == {"tp": 1, "fp": 1, "tn": 1, "fn": 0}


def frame():
    rows = []
    for site, pairs in {"a": [("sand", "sand")] * 8 + [("non-sand", "sand")] * 2,
                        "b": [("non-sand", "non-sand")] * 10,
                        "c": [("sand", "sand")] * 5 + [("non-sand", "non-sand")] * 5}.items():
        rows += [{"site": site, "reference": r, "prediction": p} for r, p in pairs]
    return pd.DataFrame(rows)


def test_site_bootstrap_resamples_sites_and_reports_undefined():
    out = site_bootstrap(frame(), draws=500, seed=1)
    assert out["sites"] == 3
    assert 0 <= out["accuracy"]["p2.5"] <= out["accuracy"]["p97.5"] <= 1
    # draws made only of site b contain no sand, so recall is sometimes undefined
    assert 0 < out["sand_recall"]["undefined_share"] < 1


def test_leave_one_site_out_and_design_effect():
    lso = leave_one_site_out(frame())
    assert lso["a"]["fp"] == 0 and lso["b"]["fp"] == 2
    data = frame()
    errors = data.reference != data.prediction
    deff = design_effect(data, errors)
    assert deff["sites"] == 3 and deff["icc"] > 0 and deff["design_effect"] > 1
    assert deff["effective_n"] < len(data)


def test_weighted_accuracy_equal_weights_matches_unweighted():
    from mheel.mapper_evaluation import weighted_accuracy
    data = frame().rename(columns={"site": "segment_id"}).assign(weight=1.0)
    out = weighted_accuracy(data)
    assert out["overall_accuracy"] == pytest.approx(28 / 30)
    assert out["clusters"] == 3 and out["overall_accuracy_se"] > 0
    # up-weighting the error-free site raises the estimate
    heavy = data.assign(weight=lambda d: d.weight.where(d.segment_id != "b", 5.0))
    assert weighted_accuracy(heavy)["overall_accuracy"] > out["overall_accuracy"]
