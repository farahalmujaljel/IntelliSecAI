"""Validate completed human review sheets, measure agreement and prepare adjudication.

    # one reviewer's sheet
    .venv/bin/python scripts/check_human_review.py validate review_sheet_Alaa.csv
    # two independent sheets: agreement plus an adjudication sheet listing disagreements
    .venv/bin/python scripts/check_human_review.py agree review_sheet_Alaa.csv review_sheet_Lina.csv
    # after adjudication is complete: final human labels, then (only then) compare with the technical labels
    .venv/bin/python scripts/check_human_review.py finalize adjudication_sheet.csv
    .venv/bin/python scripts/check_human_review.py unseal

Outputs go to outputs/review/reference_validation/human_review/results/. The
script never fills or changes a human label.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.human_review import (BINARY, adjudication_sheet, agreement, cohens_kappa,  # noqa: E402
                                validate_adjudication, validate_sheet)

PKG = ROOT / "outputs/review/reference_validation/human_review"
RESULTS = PKG / "results"
SITES = ROOT / "outputs/review/reference_validation/sites"


def package_ids() -> list[str]:
    return pd.read_csv(PKG / "reviewer/cells.csv", dtype=str).reference_id.tolist()


def read(path: str) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str).fillna("")


def write(name: str, obj) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / name
    if isinstance(obj, pd.DataFrame):
        obj.to_csv(path, index=False)
    else:
        path.write_text(json.dumps(obj, indent=2) + "\n")
    return path


def cmd_validate(a) -> int:
    report = validate_sheet(read(a.sheet), package_ids(), require_complete=a.complete)
    print(json.dumps(report, indent=2))
    return 1 if report["errors"] else 0


def cmd_agree(a) -> int:
    first, second = read(a.first), read(a.second)
    if Path(a.first).resolve() == Path(a.second).resolve():
        print("the same sheet was given twice; agreement needs two independent people")
        return 1
    checks = [validate_sheet(s, package_ids()) for s in (first, second)]
    if any(c["errors"] for c in checks):
        print(json.dumps(dict(zip((a.first, a.second), checks)), indent=2))
        return 1
    who = [c["counts"]["annotators"] for c in checks]
    if who[0] and who[0] == who[1]:
        print("both sheets have the same annotator; agreement needs two independent people")
        return 1
    result = agreement(first, second)
    cells = pd.read_csv(PKG / "reviewer/cells.csv", dtype=str).set_index("reference_id")
    by_site = {}
    for site, ids in cells.groupby("segment_id").groups.items():
        sub = agreement(first[first.reference_id.isin(ids)], second[second.reference_id.isin(ids)])
        by_site[site] = {k: sub[k] for k in ("pairs", "raw_agreement_all_labels", "pairs_both_binary", "raw_agreement_binary")}
    result |= {"sheets": [a.first, a.second], "annotators": who, "by_site": by_site}
    sheet = adjudication_sheet(first, second)
    print(json.dumps({k: result[k] for k in ("pairs", "raw_agreement_all_labels", "kappa_all_labels",
                                             "pairs_both_binary", "raw_agreement_binary", "kappa_binary")}, indent=2))
    print("wrote", write("agreement.json", result), write("adjudication_sheet.csv", sheet),
          f"({int(sheet.disagreement.sum()) if len(sheet) else 0} disagreements to adjudicate)")
    return 0


def cmd_finalize(a) -> int:
    sheet = read(a.adjudication)
    errors = validate_adjudication(sheet)
    if errors:
        print(json.dumps(errors, indent=2))
        return 1
    final = sheet[["reference_id", "corridor_id", "segment_id", "adjudicated_label", "adjudication_status"]].rename(
        columns={"adjudicated_label": "human_label"})
    final["label_source"] = "human_two_reviewer_adjudicated"
    path = write("human_labels_final.csv", final)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    write("human_labels_final.json", {"rows": len(final), "sha256": digest,
                                      "labels": final.human_label.value_counts().to_dict(),
                                      "status": "final human labels; project approval of their use is a separate decision"})
    print(final.human_label.value_counts().to_dict(), digest)
    return 0


def cmd_unseal(a) -> int:
    final_path = RESULTS / "human_labels_final.csv"
    if not final_path.is_file():
        print("no final human labels yet: run finalize first; the key stays sealed until then")
        return 1
    human = pd.read_csv(final_path, dtype=str)
    key = pd.read_csv(PKG / "sealed/key.csv", dtype=str)
    technical = pd.concat([pd.read_csv(p, dtype=str) for p in sorted(SITES.glob("*/blind_labels.csv"))])
    merged = human.merge(key, on="reference_id").merge(
        technical[["cell_id", "binary_label"]].rename(columns={"cell_id": "technical_cell_id", "binary_label": "technical_label"}),
        on="technical_cell_id", how="left")
    merged["technical_label"] = merged.technical_label.fillna("").str.replace("_", "-")
    merged["human_label"] = merged.human_label.fillna("").str.lower()
    both = merged[merged.human_label.isin(BINARY) & merged.technical_label.isin(BINARY)]
    result = {
        "cells": len(merged),
        "technical_binary": int(merged.technical_label.isin(BINARY).sum()),
        "human_binary": int(merged.human_label.isin(BINARY).sum()),
        "both_binary": len(both),
        "raw_agreement_binary": float((both.human_label == both.technical_label).mean()) if len(both) else None,
        "kappa_binary": cohens_kappa(both.human_label.tolist(), both.technical_label.tolist(), BINARY),
        "crosstab": pd.crosstab(merged.technical_label, merged.human_label).to_dict(),
        "note": "technical labels are Claude's; this measures how far the human review confirms them",
    }
    write("human_vs_technical.csv", merged)
    print(json.dumps(result, indent=2, default=int))
    write("human_vs_technical.json", json.loads(json.dumps(result, default=int)))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate"); v.add_argument("sheet"); v.add_argument("--complete", action="store_true")
    v.set_defaults(func=cmd_validate)
    g = sub.add_parser("agree"); g.add_argument("first"); g.add_argument("second"); g.set_defaults(func=cmd_agree)
    f = sub.add_parser("finalize"); f.add_argument("adjudication"); f.set_defaults(func=cmd_finalize)
    u = sub.add_parser("unseal"); u.set_defaults(func=cmd_unseal)
    ap.add_argument("--package", help="review package folder (default: the reference_validation human_review folder)")
    a = ap.parse_args()
    if a.package:
        global PKG, RESULTS
        PKG = Path(a.package).resolve()
        RESULTS = PKG / "results"
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
