"""Write and freeze the blind reference labels before any mapper scoring.

Sites registered before processing_match was recorded used the exact-only
lookup, so a missing value means "exact".

Reads outputs/review/reference_validation/blind_labels_input.json, expands it
to one row per candidate cell (unlisted cells are uncertain), refuses any
cell listed under two classes, and writes blind_labels.csv per site plus a
freeze record with SHA-256 checksums. Scoring scripts verify these checksums.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from mheel.io import sha256, write_csv, write_json

BASE = Path("outputs/review/reference_validation")
NON_SAND = {"bright_bare_soil", "vegetation", "built_surface", "other_non_sand"}


def main():
    spec = json.loads((BASE / "blind_labels_input.json").read_text())
    freeze = {"frozen_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "annotator": spec["annotator"],
              "admission_rule": spec["admission_rule"], "evidence_type": "independent",
              "approval": "technical labels; independent human approval pending", "sites": {}}
    for site, labels in spec["sites"].items():
        directory = BASE / "sites" / site
        cells = pd.read_csv(directory / "candidate_cells.csv")
        sentinel = json.loads((directory / "sentinel.json").read_text())
        footprint = json.loads((directory / "footprint.json").read_text())
        assigned = {}
        for label, entry in labels.items():
            if not isinstance(entry, dict):
                continue
            for confidence in ("high", "medium"):
                for number in entry.get(confidence, []):
                    if number in assigned:
                        raise ValueError(f"{site} cell {number} listed under two classes")
                    assigned[number] = (label, confidence, entry["rationale"])
        missing = set(assigned) - set(cells.number)
        if missing:
            raise ValueError(f"{site} labels name unknown cells {sorted(missing)}")
        rows = []
        for cell in cells.itertuples():
            label, confidence, rationale = assigned.get(cell.number, ("uncertain", "", spec["default"]["rationale"]))
            rows.append({"cell_id": cell.cell_id, "number": cell.number, "row": cell.row, "col": cell.col,
                         "longitude": cell.longitude, "latitude": cell.latitude, "label": label,
                         "binary_label": "sand" if label == "sand" else "non_sand" if label in NON_SAND else "uncertain",
                         "confidence": confidence, "rationale": rationale,
                         "reference_date": footprint["screen_reference_date"], "sentinel_scene_id": sentinel["scene_id"],
                         "processing_match": sentinel.get("processing_match", "exact"), "evidence_type": "independent",
                         "annotator": spec["annotator"], "labelled_before_predictions": True})
        write_csv(directory / "blind_labels.csv", rows, list(rows[0]))
        frame = pd.DataFrame(rows)
        freeze["sites"][site] = {"blind_labels_sha256": sha256(directory / "blind_labels.csv"),
                                 "counts": frame.binary_label.value_counts().to_dict(),
                                 "by_label": frame.label.value_counts().to_dict(), "notes": labels.get("notes")}
    write_json(BASE / "blind_labels_freeze.json", freeze)
    print(json.dumps({s: v["counts"] for s, v in freeze["sites"].items()}, indent=1))


if __name__ == "__main__":
    main()
