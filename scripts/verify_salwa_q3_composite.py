"""Reconcile the finalized Salwa Q3 raster with its catalogue and crop ledger."""
import json
from pathlib import Path

import numpy as np
import rasterio

from mheel.io import read_csv, sha256, write_json


def main():
    segment, quarter = "ahsa_salwa-s0001", "2021Q3"
    satellite = Path("outputs/satellite")
    directory = satellite / "bounded_archive_review" / segment / quarter
    catalog = json.loads((satellite / "archive_inventory/ahsa_salwa/2021Q3.json").read_text())
    expected = {r["scene_id"] for r in catalog["scenes"] if segment in r["segment_ids"]}
    [coverage] = read_csv(directory / "coverage.csv")
    if coverage["status"] != "complete":
        raise SystemExit("Q3 publication remains partial")
    stem = directory / f"{segment}_{quarter}"
    raster = stem.with_suffix(".tif")
    manifest = json.loads(stem.with_name(stem.name + "_sources.json").read_text())
    assert len(expected) == len(manifest["scene_ids"]) == 33
    assert expected == set(manifest["scene_ids"])
    assert manifest["composite_sha256"] == sha256(raster)
    ledger = json.loads((directory / "scene_audit.json").read_text())
    assert len(ledger) == 33 and {r["scene_id"] for r in ledger if r["status"] == "validated"} == expected
    for scene in expected:
        crop = directory / "crops" / f"{scene}.npz"
        checkpoint = json.loads(crop.with_suffix(".json").read_text())
        assert checkpoint["crop_sha256"] == sha256(crop)
    with rasterio.open(raster) as src:
        assert src.count == 3 and src.crs.to_epsg() == 32639 and src.res == (10, 10)
        observed = int(np.isfinite(src.read()).all(axis=0).sum())
    assert observed == int(coverage["observed_pixels"])
    assert int(coverage["scenes_expected"]) == int(coverage["scenes_validated"]) == 33
    write_json(directory / "final_verification.json", {
        "verified_crops": len(expected), "published_sources": len(manifest["scene_ids"]),
        "observed_pixels": observed, "coverage": coverage, "sha256": sha256(raster),
    })
    print("Verified all 33 crops, published sources and raster coverage")


if __name__ == "__main__":
    main()
