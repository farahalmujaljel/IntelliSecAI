"""Measure the uncached proof from its committed staging and crop artifacts."""
import argparse
import json
from pathlib import Path

import numpy as np
import rasterio

from mheel.io import read_csv, sha256, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--start-epoch", type=int, required=True)
    args = parser.parse_args()
    checkpoint = json.loads(args.checkpoint.read_text())
    audit = checkpoint["audit"]
    crop = Path(audit["crop"])
    if sha256(crop) != checkpoint["crop_sha256"]:
        raise ValueError("crop hash mismatch")
    staged = [Path(asset["asset"]) for asset in audit["assets"].values() if asset.get("temporary_stage")]
    if not staged or any(path.exists() for path in staged):
        raise ValueError("uncached staging cleanup is incomplete")
    peak = audit["peak_stage_bytes"]
    if not 0 < peak <= 400 * 1024**2:
        raise ValueError("staging cap violated")
    elapsed = args.checkpoint.stat().st_mtime - args.start_epoch
    if elapsed <= 0:
        raise ValueError("invalid measured interval")
    directory = args.checkpoint.parent.parent
    coverage = directory / "coverage.csv"
    if not coverage.is_file():
        raise ValueError("offline composite has not published")
    [row] = read_csv(coverage)
    if row["status"] != "partial" or int(row["scenes_validated"]) != 1:
        raise ValueError("expected a partial single-scene replay")
    key = f'{row["segment_id"]}_{row["quarter"]}'
    composite = directory / f"{key}.tif"
    sources = json.loads((directory / f"{key}_sources.json").read_text())
    if sources["scene_ids"] != [audit["scene_id"]] or sha256(composite) != sources["composite_sha256"]:
        raise ValueError("offline composite source manifest mismatch")
    with np.load(crop, allow_pickle=False) as data, rasterio.open(composite) as raster:
        rebuilt = np.where(data["valid"], data["bands"], np.nan)
        if not np.array_equal(rebuilt, raster.read(), equal_nan=True):
            raise ValueError("offline composite differs from reopened lossless crop")
        if int(data["valid"].sum()) != int(row["observed_pixels"]):
            raise ValueError("offline valid coverage mismatch")
    output = directory / "staging_measurement.json"
    write_json(output, {"scene_id": audit["scene_id"], "elapsed_seconds": elapsed,
                        "peak_stage_bytes": peak, "stage_cap_bytes": 400 * 1024**2,
                        "native_source_bytes": audit["native_source_bytes"],
                        "effective_mib_per_second": peak / elapsed / 1024**2,
                        "retained_crop_bytes": crop.stat().st_size,
                        "retained_crop_and_checkpoint_bytes": crop.stat().st_size + args.checkpoint.stat().st_size,
                        "crop_sha256": checkpoint["crop_sha256"],
                        "offline_composite_sha256": sources["composite_sha256"],
                        "offline_coverage_sha256": sha256(coverage)})
    print(output)


if __name__ == "__main__":
    main()
