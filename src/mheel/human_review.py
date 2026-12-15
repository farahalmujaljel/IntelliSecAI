"""Checks for human review of reference cells: sheet validation and agreement.

Human labels are recorded by people in a blinded sheet. Nothing here creates,
fills or approves a label; it only checks completed sheets, measures agreement
between independent reviewers and lists disagreements for adjudication.
"""
from __future__ import annotations

from collections import Counter

import pandas as pd

LABELS = ("sand", "non-sand", "uncertain", "unusable")
BINARY = ("sand", "non-sand")
CONFIDENCE = ("high", "medium", "low")
STATUS = ("pending", "labelled")
SURFACES = ("aeolian_sand", "sand_with_shrubs", "gravel", "bare_soil", "sabkha_salt", "rock", "asphalt",
            "built", "vegetation", "water", "mixed", "other", "")
REVIEW_COLUMNS = ["reference_id", "corridor_id", "segment_id", "quarter", "reference_date", "sentinel_date",
                  "label", "confidence", "surface_type", "unusable_reason", "annotator", "reviewer",
                  "review_date", "review_status", "notes"]
# Columns that would reveal the technical annotation or a mapper output.
LEAK_COLUMNS = {"binary_label", "technical_label", "rationale", "predicted_label", "prediction", "mapper",
                "brightness_gap", "existing_rule", "cell_id", "row", "col", "number"}


def validate_sheet(sheet: pd.DataFrame, package_ids: list[str] | None = None, *, require_complete: bool = False) -> dict:
    """Return ``{"errors": [...], "warnings": [...], "counts": {...}}`` for one reviewer's sheet."""
    errors, warnings = [], []
    sheet = sheet.fillna("").astype(str)
    missing = [c for c in REVIEW_COLUMNS if c not in sheet.columns]
    if missing:
        return {"errors": [f"missing columns: {', '.join(missing)}"], "warnings": [], "counts": {}}
    leaked = sorted(LEAK_COLUMNS & set(sheet.columns))
    if leaked:
        errors.append(f"sheet contains blinded columns: {', '.join(leaked)}")
    ids = sheet.reference_id.str.strip()
    if (ids == "").any():
        errors.append("blank reference_id")
    duplicated = sorted(ids[ids.duplicated()].unique())
    if duplicated:
        errors.append(f"duplicate reference_id: {', '.join(duplicated[:5])}")
    if package_ids is not None:
        extra = sorted(set(ids) - set(package_ids))
        absent = sorted(set(package_ids) - set(ids))
        if extra:
            errors.append(f"{len(extra)} reference_id not in the package, e.g. {extra[0]}")
        if absent:
            errors.append(f"{len(absent)} package cells missing from the sheet, e.g. {absent[0]}")
    label = sheet.label.str.strip().str.lower()
    bad = sorted(set(label) - set(LABELS) - {""})
    if bad:
        errors.append(f"invalid label values: {', '.join(bad)}")
    conf = sheet.confidence.str.strip().str.lower()
    bad_conf = sorted(set(conf) - set(CONFIDENCE) - {""})
    if bad_conf:
        errors.append(f"invalid confidence values: {', '.join(bad_conf)}")
    bad_surface = sorted(set(sheet.surface_type.str.strip()) - set(SURFACES))
    if bad_surface:
        errors.append(f"invalid surface_type values: {', '.join(bad_surface)}")
    bad_status = sorted(set(sheet.review_status.str.strip()) - set(STATUS) - {""})
    if bad_status:
        errors.append(f"invalid review_status values: {', '.join(bad_status)}")
    labelled = label != ""
    rows = lambda mask: ", ".join(ids[mask].head(5))
    for mask, message in (
        (labelled & label.isin(BINARY) & (conf == ""), "sand/non-sand label without confidence"),
        (labelled & (sheet.annotator.str.strip() == ""), "label without annotator"),
        (labelled & (sheet.review_status.str.strip() != "labelled"), "label present but review_status is not 'labelled'"),
        (~labelled & (sheet.review_status.str.strip() == "labelled"), "review_status 'labelled' without a label"),
        ((label == "unusable") & (sheet.unusable_reason.str.strip() == ""), "unusable label without unusable_reason"),
    ):
        if mask.any():
            errors.append(f"{message}: {rows(mask)}")
    if (label.isin(BINARY) & (sheet.surface_type.str.strip() == "")).any():
        warnings.append("some sand/non-sand labels have no surface_type")
    if require_complete and (~labelled).any():
        errors.append(f"{int((~labelled).sum())} cells still unlabelled")
    annotators = sorted(set(sheet.annotator.str.strip()) - {""})
    if len(annotators) > 1:
        warnings.append(f"more than one annotator in one sheet: {', '.join(annotators)}")
    counts = {"rows": len(sheet), "labelled": int(labelled.sum()),
              "labels": {k: int(v) for k, v in Counter(label[labelled]).items()},
              "annotators": annotators}
    return {"errors": errors, "warnings": warnings, "counts": counts}


def cohens_kappa(a: list[str], b: list[str], categories: tuple[str, ...] | None = None) -> float | None:
    """Cohen's kappa for two raters; ``None`` when chance agreement is 1 or there are no pairs."""
    if len(a) != len(b):
        raise ValueError("rater lists differ in length")
    n = len(a)
    if n == 0:
        return None
    cats = categories or tuple(sorted(set(a) | set(b)))
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[c] * cb[c] for c in cats) / (n * n)
    if expected >= 1.0:
        return None
    return (observed - expected) / (1.0 - expected)


def agreement(first: pd.DataFrame, second: pd.DataFrame) -> dict:
    """Agreement between two independent sheets on cells both have labelled."""
    left = first.fillna("").astype(str).set_index("reference_id")
    right = second.fillna("").astype(str).set_index("reference_id")
    common = [i for i in left.index if i in right.index and left.at[i, "label"] and right.at[i, "label"]]
    a = [left.at[i, "label"].lower() for i in common]
    b = [right.at[i, "label"].lower() for i in common]
    pairs = list(zip(a, b))
    both_binary = [(x, y) for x, y in pairs if x in BINARY and y in BINARY]
    table = pd.crosstab(pd.Series(a, name="first"), pd.Series(b, name="second")) if common else pd.DataFrame()
    result = {
        "pairs": len(common),
        "raw_agreement_all_labels": (sum(x == y for x, y in pairs) / len(pairs)) if pairs else None,
        "kappa_all_labels": cohens_kappa(a, b, LABELS),
        "pairs_both_binary": len(both_binary),
        "raw_agreement_binary": (sum(x == y for x, y in both_binary) / len(both_binary)) if both_binary else None,
        "kappa_binary": cohens_kappa([x for x, _ in both_binary], [y for _, y in both_binary], BINARY),
        "binary_in_one_only": sum((x in BINARY) != (y in BINARY) for x, y in pairs),
        "confusion": {str(r): {str(c): int(table.at[r, c]) for c in table.columns} for r in table.index},
        "note": ("kappa is reported only as a summary; with few disagreements or one dominant class it is "
                 "unstable, so read it with the raw agreement and the confusion table"),
    }
    return result


def adjudication_sheet(first: pd.DataFrame, second: pd.DataFrame) -> pd.DataFrame:
    """Cells labelled by both reviewers, with a blank adjudication for every disagreement."""
    left = first.fillna("").astype(str).set_index("reference_id")
    right = second.fillna("").astype(str).set_index("reference_id")
    rows = []
    for rid in left.index:
        if rid not in right.index:
            continue
        la, lb = left.at[rid, "label"].lower(), right.at[rid, "label"].lower()
        if not la or not lb:
            continue
        rows.append({"reference_id": rid, "corridor_id": left.at[rid, "corridor_id"],
                     "segment_id": left.at[rid, "segment_id"],
                     "label_first": la, "annotator_first": left.at[rid, "annotator"],
                     "label_second": lb, "annotator_second": right.at[rid, "annotator"],
                     "disagreement": la != lb,
                     "adjudicated_label": la if la == lb else "", "adjudicator": "",
                     "adjudication_notes": "" if la != lb else "agreed; no adjudication needed",
                     "adjudication_status": "agreed" if la == lb else "pending"})
    return pd.DataFrame(rows)


def validate_adjudication(sheet: pd.DataFrame) -> list[str]:
    sheet = sheet.fillna("").astype(str)
    errors = []
    pending = sheet[sheet.disagreement.str.lower().isin(["true", "1"])]
    bad = pending[~pending.adjudicated_label.str.lower().isin(LABELS)]
    if len(bad):
        errors.append(f"{len(bad)} disagreements without a valid adjudicated_label")
    if len(pending) and (pending.adjudicator.str.strip() == "").any():
        errors.append("adjudicated rows without adjudicator")
    for _, row in pending.iterrows():
        if row.adjudicator.strip() and row.adjudicator.strip() in {row.annotator_first.strip(), row.annotator_second.strip()}:
            errors.append(f"{row.reference_id}: adjudicator is one of the two annotators")
    return errors
