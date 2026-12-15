import subprocess
import sys
from pathlib import Path

import pandas as pd

from mheel.human_review import REVIEW_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check_human_review.py"


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def sheet(path, annotator, labels):
    rows = []
    for i, label in enumerate(labels, 1):
        row = {c: "" for c in REVIEW_COLUMNS}
        row.update(reference_id=f"RV-{i:04d}", corridor_id="ahsa_salwa", segment_id="ahsa_salwa-s0001", quarter="2021Q1",
                   label=label, confidence="high" if label in ("sand", "non-sand") else "", annotator=annotator,
                   surface_type="aeolian_sand" if label == "sand" else "gravel" if label == "non-sand" else "",
                   review_status="labelled")
        rows.append(row)
    pd.DataFrame(rows).to_csv(path, index=False)


def test_validate_agree_finalize_round_trip(tmp_path):
    pkg = tmp_path / "pkg"
    (pkg / "reviewer").mkdir(parents=True)
    pd.DataFrame({"reference_id": [f"RV-{i:04d}" for i in range(1, 5)],
                  "segment_id": ["ahsa_salwa-s0001"] * 4}).to_csv(pkg / "reviewer/cells.csv", index=False)
    sheet(tmp_path / "a.csv", "A", ["sand", "sand", "non-sand", "uncertain"])
    sheet(tmp_path / "b.csv", "B", ["sand", "non-sand", "non-sand", "uncertain"])
    assert run("--package", str(pkg), "validate", str(tmp_path / "a.csv"), "--complete").returncode == 0
    same = run("--package", str(pkg), "agree", str(tmp_path / "a.csv"), str(tmp_path / "a.csv"))
    assert same.returncode == 1 and "same sheet" in same.stdout
    sheet(tmp_path / "a2.csv", "A", ["sand", "sand", "non-sand", "sand"])
    same_person = run("--package", str(pkg), "agree", str(tmp_path / "a.csv"), str(tmp_path / "a2.csv"))
    assert same_person.returncode == 1 and "same annotator" in same_person.stdout
    assert run("--package", str(pkg), "agree", str(tmp_path / "a.csv"), str(tmp_path / "b.csv")).returncode == 0
    adjudication = pkg / "results/adjudication_sheet.csv"
    assert run("--package", str(pkg), "finalize", str(adjudication)).returncode == 1
    sheet_ = pd.read_csv(adjudication, dtype=str).fillna("")
    sheet_.loc[sheet_.disagreement == "True", ["adjudicated_label", "adjudicator"]] = ["non-sand", "C"]
    sheet_.to_csv(adjudication, index=False)
    assert run("--package", str(pkg), "finalize", str(adjudication)).returncode == 0
    final = pd.read_csv(pkg / "results/human_labels_final.csv")
    assert final.human_label.tolist() == ["sand", "non-sand", "non-sand", "uncertain"]
    assert run("--package", str(tmp_path / "empty"), "unseal").returncode == 1
