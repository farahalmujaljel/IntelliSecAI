"""Record the evidence that the brightness-gap mapper was frozen before the labels were opened.

    PYTHONPATH=scripts .venv/bin/python scripts/preregistration_evidence.py

Checks, without modifying any frozen file:
  1. the frozen threshold is reproduced exactly from the 18 development points
     alone (scripts/compare_mapper_candidates.gap_threshold), so it cannot
     depend on the independent labels;
  2. the development input matches the SHA-256 recorded in the frozen record;
  3. every site's blind_labels.csv matches its freeze record;
  4. the scores (independent_metrics.json) name the frozen record's SHA-256;
  5. the file times order mapper freeze < label freeze < predictions.
File times are local filesystem evidence, not an external timestamp; checks 1-4
are the reproducible part. Writes preregistration_evidence.json and REPRODUCE.md
under outputs/review/reference_validation/.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/review/reference_validation"
FROZEN = BASE / "mapper_diagnostics/frozen_mappers.json"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")


def main() -> int:
    spec = importlib.util.spec_from_file_location("compare", ROOT / "scripts/compare_mapper_candidates.py")
    compare = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compare)
    frozen = json.loads(FROZEN.read_text())
    development = ROOT / frozen["development_input"]
    points = pd.read_csv(development)
    recomputed = compare.gap_threshold(points)
    stored = frozen["mappers"]["brightness_gap"]["brightness_min"]
    freeze = json.loads((BASE / "blind_labels_freeze.json").read_text())
    labels_ok = {site: sha(BASE / "sites" / site / "blind_labels.csv") == record["blind_labels_sha256"]
                 for site, record in freeze["sites"].items()}
    metrics = json.loads((BASE / "independent_metrics.json").read_text())
    times = {"frozen_mappers.json": mtime(FROZEN), "blind_labels_freeze.json": mtime(BASE / "blind_labels_freeze.json"),
             "freeze_record_frozen_utc": freeze["frozen_utc"],
             "independent_predictions.csv": mtime(BASE / "independent_predictions.csv")}
    evidence = {
        "checked_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "frozen_mappers_sha256": sha(FROZEN),
        "brightness_gap": frozen["mappers"]["brightness_gap"],
        "checks": {
            "threshold_reproduced_from_development_only": recomputed == stored,
            "recomputed_threshold": recomputed, "stored_threshold": stored,
            "development_points": len(points),
            "development_sites": points.segment_id.value_counts().to_dict(),
            "development_labels": points.reference_label.value_counts().to_dict(),
            "development_input_sha256_matches_record": sha(development) == frozen["development_input_sha256"],
            "label_files_match_freeze": labels_ok,
            "scores_cite_frozen_record": metrics["frozen_mappers_sha256"] == sha(FROZEN),
            "file_time_order_mapper_before_labels_before_predictions":
                times["frozen_mappers.json"] < times["freeze_record_frozen_utc"] < times["independent_predictions.csv"],
        },
        "file_times_utc": times,
        "code_commit_with_freeze_scripts": "1af46ac (2026-12-14 18:51:32 UTC)",
        "caveat": ("file times are local filesystem evidence; the reproducible evidence is that the threshold "
                   "follows from the development input alone and every later file cites the frozen checksum"),
    }
    (BASE / "preregistration_evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    (BASE / "REPRODUCE.md").write_text(REPRODUCE)
    print(json.dumps(evidence["checks"], indent=2))
    return 0 if all(v for k, v in evidence["checks"].items() if isinstance(v, bool)) and all(labels_ok.values()) else 1


REPRODUCE = """# Reproducing the reference validation (branch work/reference-validation)

Frozen mapper: `mapper_diagnostics/frozen_mappers.json`
(SHA-256 773a736deac0e62b5fba0dbfcad6a345705048a65608ef3f72a9a873ee1300c1).
Primary candidate `brightness_gap`: NDVI <= 0.2, brightness (B04+B08+B11)/3 >= 0.505116656422615,
B11 >= 0.08; BOA reflectance (DN + offset) / 10000 from the exact catalogued L2A product.
Pre-registration evidence: `preregistration_evidence.json`.

Labels are technical (one annotator, Claude), not human-approved.

```bash
# 1. pre-registration checks (threshold from development data only; checksum chain)
PYTHONPATH=scripts .venv/bin/python scripts/preregistration_evidence.py
# 2. re-score the frozen mappers on the frozen labels (no fitting)
.venv/bin/python scripts/score_frozen_mappers.py
.venv/bin/python scripts/evaluate_frozen_mappers.py
# 3. Sentinel-2 cell maps (licence-safe; no basemap imagery)
.venv/bin/python scripts/sentinel_cell_maps.py
# 4. rebuild the Esri-based images locally (needs internet; not transferred)
.venv/bin/python scripts/register_reference_site.py <segment> [--scene <scene_id from sentinel.json>]
.venv/bin/python scripts/blind_cell_sheet.py <segment>
.venv/bin/python scripts/build_human_review_package.py
#    then confirm each site's reference.json tiles_sha256 is unchanged
```

`register_reference_site.py` rewrites footprint, reference, Sentinel and registration files for the
site, so run it in a scratch checkout or compare against the transferred copies before replacing them.
"""

if __name__ == "__main__":
    raise SystemExit(main())
