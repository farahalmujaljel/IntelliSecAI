import pandas as pd
import pytest

from mheel.human_review import (REVIEW_COLUMNS, adjudication_sheet, agreement, cohens_kappa,
                                validate_adjudication, validate_sheet)


def sheet(labels, annotator="A", **extra):
    rows = []
    for i, label in enumerate(labels, 1):
        row = {c: "" for c in REVIEW_COLUMNS}
        row.update(reference_id=f"RV-{i:04d}", corridor_id="ahsa_salwa", segment_id="ahsa_salwa-s0001",
                   quarter="2021Q1", label=label, review_status="labelled" if label else "pending",
                   annotator=annotator if label else "", confidence="high" if label in ("sand", "non-sand") else "",
                   surface_type="aeolian_sand" if label == "sand" else "", unusable_reason="cloud" if label == "unusable" else "")
        row.update(extra)
        rows.append(row)
    return pd.DataFrame(rows)


def test_valid_sheet_passes_and_counts():
    report = validate_sheet(sheet(["sand", "non-sand", "uncertain", "unusable", ""]), [f"RV-{i:04d}" for i in range(1, 6)])
    assert report["errors"] == []
    assert report["counts"]["labelled"] == 4
    assert validate_sheet(sheet(["sand", ""]), require_complete=True)["errors"]


def test_sheet_errors_are_reported():
    bad = sheet(["sand", "dune", "non-sand"])
    bad.loc[2, "confidence"] = ""
    errors = " | ".join(validate_sheet(bad, ["RV-0001", "RV-0002", "RV-0004"])["errors"])
    assert "invalid label values: dune" in errors
    assert "without confidence" in errors
    assert "not in the package" in errors and "missing from the sheet" in errors
    leaked = sheet(["sand"]).assign(binary_label="sand")
    assert any("blinded" in e for e in validate_sheet(leaked)["errors"])
    unusable = sheet(["unusable"]).assign(unusable_reason="")
    assert any("unusable_reason" in e for e in validate_sheet(unusable)["errors"])


def test_kappa_known_values():
    assert cohens_kappa(["sand", "non-sand"] * 5, ["sand", "non-sand"] * 5) == pytest.approx(1.0)
    # 20 pairs: 15 agree; marginals give expected agreement 0.5 -> kappa 0.5
    a = ["sand"] * 10 + ["non-sand"] * 10
    b = ["sand"] * 7 + ["non-sand"] * 3 + ["non-sand"] * 8 + ["sand"] * 2
    assert cohens_kappa(a, b) == pytest.approx((0.75 - 0.5) / 0.5)
    assert cohens_kappa(["sand"] * 4, ["sand"] * 4) is None
    assert cohens_kappa([], []) is None


def test_agreement_and_adjudication():
    first = sheet(["sand", "sand", "non-sand", "uncertain", ""], annotator="A")
    second = sheet(["sand", "non-sand", "non-sand", "sand", "sand"], annotator="B")
    result = agreement(first, second)
    assert result["pairs"] == 4 and result["pairs_both_binary"] == 3
    assert result["raw_agreement_binary"] == pytest.approx(2 / 3)
    assert result["binary_in_one_only"] == 1
    adj = adjudication_sheet(first, second)
    assert adj.disagreement.tolist() == [False, True, False, True]
    assert validate_adjudication(adj)
    adj.loc[adj.disagreement, "adjudicated_label"] = ["non-sand", "uncertain"]
    adj.loc[adj.disagreement, "adjudicator"] = "A"
    assert any("one of the two annotators" in e for e in validate_adjudication(adj))
    adj.loc[adj.disagreement, "adjudicator"] = "C"
    assert validate_adjudication(adj) == []
