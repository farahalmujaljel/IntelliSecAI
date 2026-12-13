"""Acquire the single fixed Sentinel scene needed for blind s0030 review."""
from __future__ import annotations

import fcntl
import json
from pathlib import Path

from mheel.io import load_config
from mheel.satellite_review import build_satellite_review


SCENE = "S2B_MSIL2A_20240829T071619_N0511_R006_T39RUH_20240829T105244"
SEGMENT = "ahsa_salwa-s0030"
QUARTER = "2024Q3"


def main() -> None:
    config, root = load_config("configs/paper_2027.json")
    inventory = json.loads((root / "outputs/satellite/archive_inventory/ahsa_salwa/2024Q3.json").read_text())
    matches = [row for row in inventory["scenes"] if row["scene_id"] == SCENE and SEGMENT in row["segment_ids"]]
    if len(matches) != 1:
        raise RuntimeError(f"expected one exact inventory scene, found {len(matches)}")
    directory = root / "outputs/satellite/bounded_archive_review" / SEGMENT / QUARTER
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        build_satellite_review(config, root, archive_batch={
            "segment": SEGMENT,
            "quarter": QUARTER,
            "dates": ("2024-07-01", "2024-09-30"),
            "rows": matches,
            "stage_bytes": 400 * 1024**2,
            "checkpoint_only": True,
        })
    print(directory / "crops" / f"{SCENE}.npz")


if __name__ == "__main__":
    main()
