"""Does the live World Imagery service still show the dated capture each site used?

    .venv/bin/python scripts/check_reference_currency.py

Reviewers view the reference imagery online in an Esri viewer rather than from
exported files. That is only valid while the live basemap still shows the
capture recorded in each site's reference.json. For every site this fetches
the same tiles in memory, hashes them the same way, and queries the live source
metadata at the site. Nothing is written except a small JSON report; no
imagery is saved.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import requests
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.reference_validation import ESRI, reference_footprints  # noqa: E402

SITES = ROOT / "outputs/review/reference_validation/sites"
OUT = ROOT / "outputs/review/reference_validation/human_review/reference_currency.json"


def live_hash(ref: dict) -> str:
    digests = []
    with requests.Session() as session:
        for row in range(ref["tile_rows"][0], ref["tile_rows"][1] + 1):
            for col in range(ref["tile_cols"][0], ref["tile_cols"][1] + 1):
                response = session.get(f"{ESRI}/tile/{ref['zoom']}/{row}/{col}", timeout=60)
                response.raise_for_status()
                digests.append(hashlib.sha256(response.content).hexdigest())
    return hashlib.sha256("".join(digests).encode()).hexdigest()


def main() -> int:
    report = {}
    for site in sorted(p for p in SITES.iterdir() if p.is_dir()):
        ref = json.loads((site / "reference.json").read_text())
        foot = json.loads((site / "footprint.json").read_text())
        recorded = sorted({str(f["SRC_DATE"]) for f in foot["covering_footprints"]})
        left, bottom, right, top = ref["bbox"]
        to_wgs = Transformer.from_crs(ref["wkid"], 4326, always_xy=True)
        x, y = to_wgs.transform((left + right) / 2, (bottom + top) / 2)
        live = reference_footprints((x - 1e-4, y - 1e-4, x + 1e-4, y + 1e-4))
        dates = sorted({str(f["attributes"].get("SRC_DATE")) for f in live})
        now = live_hash(ref)
        report[site.name] = {"recorded_tiles_sha256": ref["tiles_sha256"], "live_tiles_sha256": now,
                             "tiles_unchanged": now == ref["tiles_sha256"], "live_src_dates_at_centre": dates,
                             "recorded_src_dates": recorded, "dates_unchanged": dates == recorded,
                             "centre_wgs84": [round(x, 6), round(y, 6)]}
        print(site.name, "unchanged" if now == ref["tiles_sha256"] else "CHANGED", dates)
    OUT.write_text(json.dumps(report, indent=2) + "\n")
    return 0 if all(v["tiles_unchanged"] and v["dates_unchanged"] for v in report.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
