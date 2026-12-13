"""Write an exact live ledger for the active Salwa s0001 2021Q3 batch."""
from __future__ import annotations

import json
from pathlib import Path

from mheel.io import sha256, write_csv, write_json


SCENE_ROOT = Path("outputs/satellite/bounded_archive_review/ahsa_salwa-s0001/2021Q3")
INVENTORY = Path("outputs/satellite/archive_inventory/ahsa_salwa/2021Q3.json")


def main() -> None:
    catalog = json.loads(INVENTORY.read_text())
    expected = sorted((row for row in catalog["scenes"] if "ahsa_salwa-s0001" in row["segment_ids"]),
                      key=lambda row: (row["acquisition_utc"], row["scene_id"]))
    checkpoints = {}
    for path in (SCENE_ROOT / "crops").glob("*.json"):
        payload = json.loads(path.read_text())
        crop = path.with_suffix(".npz")
        audit = payload["audit"]
        valid = crop.is_file() and sha256(crop) == payload["crop_sha256"] and audit.get("status") == "validated"
        checkpoints[path.stem] = (valid, audit)
    stage_directories = [path for path in (SCENE_ROOT / "_stage").glob("*") if path.is_dir() and any(path.iterdir())]
    staged_files = [(item.stat().st_mtime, directory.name, item)
                    for directory in stage_directories for item in directory.iterdir() if item.is_file()]
    active_stage = max(staged_files)[1] if staged_files else None
    staging = {path.name for path in stage_directories}
    published_audit = {row["scene_id"]: row for row in
                       json.loads((SCENE_ROOT / "scene_audit.json").read_text())}
    rows = []
    for scene in expected:
        scene_id = scene["scene_id"]
        if scene_id in checkpoints and checkpoints[scene_id][0]:
            status, reason = "validated_crop", "checksummed lossless crop committed"
        elif published_audit.get(scene_id, {}).get("status") == "failed":
            failure = published_audit[scene_id]
            status = "failed"
            reason = "; ".join(str(value) for value in (
                failure.get("request_stage"), failure.get("error_type"), failure.get("error_message")) if value)
        elif scene_id == active_stage:
            status, reason = "in_progress", "native asset transfer active; no failure recorded"
        elif scene_id in staging:
            status, reason = "retained_stage", "queued with complete retained bands from an earlier attempt"
        else:
            status, reason = "queued", "not yet attempted by the single active writer"
        rows.append({"scene_id": scene_id, "acquisition_utc": scene["acquisition_utc"],
                     "status": status, "reason": reason})
    write_csv(SCENE_ROOT / "live_scene_ledger.csv", rows, list(rows[0]))
    counts = {status: sum(row["status"] == status for row in rows)
              for status in ("validated_crop", "failed", "in_progress", "retained_stage", "queued")}
    write_json(SCENE_ROOT / "live_status.json", {
        "expected": len(rows), **counts,
        "inventory_sha256": sha256(INVENTORY),
        "published_composite_status": "partial_until_writer_atomically_republishes",
    })
    print({"expected": len(rows), **counts})


if __name__ == "__main__":
    main()
