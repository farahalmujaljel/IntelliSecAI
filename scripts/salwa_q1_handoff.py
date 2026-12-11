"""Replay five Salwa crops offline or resume the full Q1 batch."""
import argparse
import fcntl
import json
from pathlib import Path
import shutil
from threading import Event, Thread
from unittest.mock import patch
from uuid import uuid4

import rasterio

from mheel.io import load_config, sha256, write_json
from mheel.satellite_archive import _write_checkpoint
from mheel.satellite_review import build_satellite_review


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("smoke", "resume"))
    mode = parser.parse_args().mode
    config, root = load_config("configs/project.json")
    outputs = root / config["paths"]["outputs"]
    corridor, segment, quarter = "ahsa_salwa", "ahsa_salwa-s0001", "2021Q1"
    satellite = outputs / "satellite"
    base = satellite / "bounded_archive_review"
    source = base / segment / quarter
    catalog = json.loads((satellite / "archive_inventory" / corridor / f"{quarter}.json").read_text())
    rows = sorted((row for row in catalog["scenes"] if segment in row["segment_ids"]),
                  key=lambda row: (row["acquisition_utc"], row["scene_id"]))
    if catalog["summary"]["status"] != "catalogue_complete" or len(rows) != 29:
        raise ValueError("Expected the complete 29-scene inventory")
    dates = tuple(value[:10] for value in catalog["query"]["datetime"].split("/"))
    batch = dict(segment=segment, quarter=quarter, dates=dates, rows=rows, stage_bytes=400 * 1024**2)
    if mode == "smoke":
        scratch = outputs / "salwa_q1_smoke" / uuid4().hex
        report = scratch.parent / "summary.json"
        try:
            config["paths"]["outputs"] = str(scratch.relative_to(root))
            review = scratch / "satellite" / "bounded_archive_review" / segment / quarter
            crops = review / "crops"
            crops.mkdir(parents=True)
            for row in rows[:5]:
                stem = row["scene_id"]
                checkpoint = source / "crops" / f"{stem}.json"
                crop = checkpoint.with_suffix(".npz")
                saved = json.loads(checkpoint.read_text())
                if (saved["audit"]["status"] != "validated" or saved["audit"]["scene_id"] != stem
                        or sha256(crop) != saved["crop_sha256"]):
                    raise ValueError("Invalid smoke input")
                # The replay branch may clean staged assets. Give it no live paths.
                for asset in saved["audit"]["assets"].values():
                    asset["temporary_stage"] = False
                write_json(crops / checkpoint.name, saved)
                shutil.copyfile(crop, crops / crop.name)
            with patch("mheel.satellite_review.credentials",
                       side_effect=RuntimeError("Offline smoke test requires crop replay")):
                [coverage] = build_satellite_review(config, root, limit=5, archive_batch=batch)
            if coverage["status"] != "partial" or coverage["scenes_validated"] != 5:
                raise ValueError("Expected five replayed scenes and partial coverage")
            tif = review / f"{segment}_{quarter}.tif"
            with rasterio.open(tif) as raster:
                if raster.count != 3 or raster.crs is None:
                    raise ValueError("Invalid smoke composite")
                raster.read()
            write_json(report, {"result": "pass", "coverage": coverage,
                                "composite": str(tif.relative_to(root))})
        except Exception as exc:
            write_json(report, {"result": "fail", "error": str(exc)})
            raise
        print(report)
        return

    source.mkdir(parents=True, exist_ok=True)
    status_file = satellite / "salwa_q1_resume_status.json"
    with (source / ".writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stop = Event()

        def report(state, **details):
            audit_path = source / "scene_audit.json"
            audit = json.loads(audit_path.read_text()) if audit_path.exists() else []
            write_json(status_file, {"status": state, "expected": len(rows),
                                     "validated": sum(row["status"] == "validated" for row in audit),
                                     "last_scene": audit[-1]["scene_id"] if audit else None, **details})

        def progress():
            while not stop.wait(10):
                report("running")

        report("running")
        monitor = Thread(target=progress, daemon=True)
        monitor.start()
        status = "failed_or_interrupted"
        try:
            coverage = build_satellite_review(config, root, archive_batch=batch)
            _write_checkpoint(base, corridor, quarter, coverage)
            status = "complete" if coverage and coverage[0]["status"] == "complete" else "partial"
        finally:
            stop.set()
            monitor.join()
            report(status)
        if status != "complete":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
