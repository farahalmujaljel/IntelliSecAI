"""Reconcile the finalized Salwa Q3 raster with its catalogue and crop ledger."""
import argparse
import json
from pathlib import Path

import numpy as np
import rasterio

from mheel.io import read_csv, sha256, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--segment", default="ahsa_salwa-s0001")
    parser.add_argument("--quarter", default="2021Q3")
    args = parser.parse_args()
    segment, quarter = args.segment, args.quarter
    corridor = segment.rsplit("-", 1)[0]
    satellite = Path("outputs/satellite")
    directory = satellite / "bounded_archive_review" / segment / quarter
    catalog = json.loads((satellite / "archive_inventory" / corridor / f"{quarter}.json").read_text())
    expected = {r["scene_id"] for r in catalog["scenes"] if segment in r["segment_ids"]}
    [coverage] = read_csv(directory / "coverage.csv")
    if coverage["status"] != "complete":
        raise SystemExit(f"{segment} {quarter} publication remains partial")
    stem = directory / f"{segment}_{quarter}"
    raster = stem.with_suffix(".tif")
    manifest = json.loads(stem.with_name(stem.name + "_sources.json").read_text())
    assert len(expected) == len(manifest["scene_ids"]) > 0
    assert expected == set(manifest["scene_ids"])
    assert manifest["composite_sha256"] == sha256(raster)
    ledger = json.loads((directory / "scene_audit.json").read_text())
    assert len(ledger) == len(expected) and {r["scene_id"] for r in ledger if r["status"] == "validated"} == expected
    for scene in expected:
        crop = directory / "crops" / f"{scene}.npz"
        checkpoint = json.loads(crop.with_suffix(".json").read_text())
        assert checkpoint["crop_sha256"] == sha256(crop)
    with rasterio.open(raster) as src:
        assert src.count == 3 and src.crs.to_epsg() == 32639 and src.res == (10, 10)
        observed = int(np.isfinite(src.read()).all(axis=0).sum())
    assert observed == int(coverage["observed_pixels"])
    assert int(coverage["scenes_expected"]) == int(coverage["scenes_validated"]) == len(expected)
    write_json(directory / "final_verification.json", {
        "verified_crops": len(expected), "published_sources": len(manifest["scene_ids"]),
        "observed_pixels": observed, "coverage": coverage, "sha256": sha256(raster),
    })
    print(f"Verified all {len(expected)} crops, published sources and raster coverage")


if __name__ == "__main__":
    main()
