"""Acquire the single fixed Sentinel scene needed for blind s0030 review."""
from __future__ import annotations

import argparse
import fcntl
import json
from pathlib import Path

from mheel.io import load_config
from mheel.satellite_review import build_satellite_review


SCENE = "S2B_MSIL2A_20240829T071619_N0511_R006_T39RUH_20240829T105244"
SEGMENT = "ahsa_salwa-s0030"
QUARTER = "2024Q3"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--segment", default=SEGMENT)
    parser.add_argument("--quarter", default=QUARTER)
    parser.add_argument("--scene", default=SCENE)
    args = parser.parse_args()
    config, root = load_config("configs/paper_2027.json")
    corridor = args.segment.rsplit("-", 1)[0]
    if corridor not in {row["id"] for row in config["corridors"]}:
        parser.error("segment must belong to an active paper corridor")
    inventory = json.loads((root / "outputs/satellite/archive_inventory" / corridor / f"{args.quarter}.json").read_text())
    matches = [row for row in inventory["scenes"] if row["scene_id"] == args.scene and args.segment in row["segment_ids"]]
    if len(matches) != 1:
        raise RuntimeError(f"expected one exact inventory scene, found {len(matches)}")
    directory = root / "outputs/satellite/bounded_archive_review" / args.segment / args.quarter
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        build_satellite_review(config, root, archive_batch={
            "segment": args.segment,
            "quarter": args.quarter,
            "dates": tuple(value[:10] for value in inventory["query"]["datetime"].split("/")),
            "rows": matches,
            "stage_bytes": 400 * 1024**2,
            "checkpoint_only": True,
        })
    crop = directory / "crops" / f"{args.scene}.npz"
    if not crop.is_file():
        raise SystemExit(f"Missing validated crop. See {directory / 'crop_attempt_audit.json'}")
    print(crop)


if __name__ == "__main__":
    main()
