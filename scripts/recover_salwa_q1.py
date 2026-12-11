"""Resume one bounded Q1 writer, retaining verified crops and native assets."""
import argparse
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo

import rasterio

from mheel.io import load_config, sha256, write_json
from mheel.satellite_archive import _write_checkpoint
from mheel.satellite_review import build_satellite_review


def backup(root, paths, destination, label):
    """Create an immutable archive keyed by its file manifest."""
    import hashlib

    manifest = [{"path": str(p.relative_to(root)), "size": p.stat().st_size,
                 "sha256": sha256(p)} for p in sorted(paths)]
    encoded = json.dumps({"label": label, "files": manifest}, indent=2)
    version = hashlib.sha256(encoded.encode()).hexdigest()[:12]
    target = destination / f"{label} {version}.zip"
    if target.exists():
        with ZipFile(target) as archive:
            if archive.read("manifest.json") != encoded.encode() or archive.testzip() is not None:
                raise ValueError("existing backup failed verification")
        return target
    # Assemble outside Drive. Copy under a temporary name to protect retries.
    with NamedTemporaryFile(suffix=".zip") as scratch:
        with ZipFile(scratch.name, "w", ZIP_DEFLATED) as archive:
            for p in paths:
                archive.write(p, p.relative_to(root))
            archive.writestr("manifest.json", encoded)
        with NamedTemporaryFile(dir=destination, suffix=".uploading", delete=False) as tmp:
            pending = Path(tmp.name)
        try:
            shutil.copyfile(scratch.name, pending)
            if sha256(pending) != sha256(Path(scratch.name)):
                raise ValueError("backup copy checksum mismatch")
            pending.rename(target)
        finally:
            pending.unlink(missing_ok=True)
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--drive", type=Path, required=True)
    parser.add_argument("--snapshot-only", action="store_true")
    args = parser.parse_args()
    config, root = load_config("configs/project.json")
    satellite = root / config["paths"]["outputs"] / "satellite"
    base = satellite / "bounded_archive_review"
    corridor, segment, quarter = "ahsa_salwa", "ahsa_salwa-s0001", "2021Q1"
    source = base / segment / quarter
    inventory = satellite / "archive_inventory" / corridor / f"{quarter}.json"
    catalog = json.loads(inventory.read_text())
    rows = sorted((r for r in catalog["scenes"] if segment in r["segment_ids"]),
                  key=lambda r: (r["acquisition_utc"], r["scene_id"]))
    if len(rows) != 29 or catalog["summary"]["status"] != "catalogue_complete":
        raise ValueError("Expected the complete 29-scene inventory")
    required = {r["scene_id"] for r in rows}
    batch = dict(segment=segment, quarter=quarter, dates=tuple(
        v[:10] for v in catalog["query"]["datetime"].split("/")), stage_bytes=400 * 1024**2)
    audit_path = source / "scene_audit.json"
    status_path = satellite / "salwa_q1_resume_status.json"
    vault = satellite / "salwa_q1_native_vault"
    riyadh = ZoneInfo("Asia/Riyadh")
    drive_status = {}
    with (source / ".writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        audit = {row["scene_id"]: row for row in json.loads(audit_path.read_text())}

        def checkpoints():
            valid = {}
            for f in (source / "crops").glob("*.json"):
                data = json.loads(f.read_text())
                if (f.stem not in required or data["audit"]["scene_id"] != f.stem
                        or data["audit"]["status"] != "validated"
                        or sha256(f.with_suffix(".npz")) != data["crop_sha256"]):
                    raise ValueError("Invalid crop checkpoint")
                valid[f.stem] = f
            return valid

        def snapshot(valid, complete=False):
            files = [inventory, root / "data/processed/geometry.gpkg", audit_path]
            files += [p for f in valid.values() for p in (f, f.with_suffix(".npz"))]
            label = f"Checkpoint backup - {len(valid)} of 29"
            if complete:
                label = "Complete 2021Q1"
                files += [source / f"{segment}_{quarter}{suffix}" for suffix in
                          (".tif", "_sources.json", "_false_color.png", "_provisional.png")]
                files.append(source / "coverage.csv")
            try:
                path = backup(root, files, args.drive, label)
                drive_status.update(state="written_locally_remote_verification_pending", file=path.name,
                                    size=path.stat().st_size, sha256=sha256(path))
                print(path, flush=True)
            except Exception as exc:
                drive_status.update(state="retry_needed", reason=type(exc).__name__)

        def status(state, current=None, blocker=None):
            valid = checkpoints()
            newest = max((f.stat().st_mtime for f in valid.values()), default=None)
            write_json(status_path, dict(status=state, pid=os.getpid() if state == "running" else None,
                       validated=len(valid), required=len(rows), current_scene=current,
                       last_checkpoint_riyadh=datetime.fromtimestamp(newest, riyadh).isoformat() if newest else None,
                       blocker=blocker, drive=drive_status,
                       audit_outcome={"forecasting_ready": False, "complete_q1": state == "complete",
                                      "reason": "No approved mapping or credible chronological holdout cohort",
                                      "later_batches_started": False}))

        # Keep native assets outside the active cap between scenes. Only
        # checksum-attested assets can be brought back into active staging.
        known = {}
        for d in satellite.glob("salwa-q1-stage-backup-*"):
            for record in json.loads((d / "manifest.json").read_text()):
                path = d / record["backup"]
                if path.is_file() and sha256(path) == record["sha256"]:
                    known[record["original"]] = (path, record["sha256"])
        for entry in audit.values():
            for asset in entry.get("assets", {}).values():
                original = asset["asset"]
                if not asset.get("temporary_stage"):
                    continue
                p = Path(original)
                digest = asset["sha256"]
                stored = vault / entry["scene_id"] / digest / p.name
                if stored.is_file() and sha256(stored) == digest:
                    known[original] = (stored, digest)

        def park(keep=None):
            for p in (source / "_stage").glob("*/*"):
                if not p.is_file() or p.parent.name == keep:
                    continue
                relative = str(p.relative_to(root))
                digest = sha256(p)
                recorded = [asset["sha256"] for asset in audit.get(p.parent.name, {}).get("assets", {}).values()
                            if asset["asset"] == relative]
                prior = known.get(relative)
                destination = vault / p.parent.name / digest / p.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not destination.exists():
                    p.rename(destination)
                elif sha256(destination) == digest:
                    p.unlink()
                else:
                    raise ValueError("Vault collision")
                if digest in recorded or (prior and prior[1] == digest):
                    known[relative] = (destination, digest)

        valid = checkpoints()
        snapshot(valid)
        if args.snapshot_only:
            if drive_status["state"] == "retry_needed":
                raise SystemExit(1)
            return
        status("running")
        last_snapshot = len(valid)
        try:
            queue_path = satellite / "bounded_archive_queue.json"
            queue = json.loads(queue_path.read_text())
            queue[f"{corridor}/{quarter}"] = "running"
            write_json(queue_path, queue)
            park()
            for row in rows:
                scene = row["scene_id"]
                if scene in valid:
                    continue
                status("running", scene)
                for original, (stored, digest) in known.items():
                    target = root / original
                    if target.parent.name == scene and sha256(stored) == digest:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(stored, target)
                build_satellite_review(config, root, archive_batch={
                    **batch, "rows": [row], "checkpoint_only": True, "reserve_scene": True})
                [attempt] = json.loads((source / "crop_attempt_audit.json").read_text())
                if attempt["scene_id"] != scene:
                    raise ValueError("Unexpected attempt audit")
                audit[scene] = attempt
                write_json(audit_path, [audit[r["scene_id"]] for r in rows if r["scene_id"] in audit])
                park()
                valid = checkpoints()
                if scene not in valid:
                    if len(valid) != last_snapshot:
                        snapshot(valid)
                    queue[f"{corridor}/{quarter}"] = "retryable_partial_or_failed"
                    write_json(queue_path, queue)
                    status("blocked", scene, {key: attempt.get(key) for key in
                           ("request_stage", "http_status", "error_message")})
                    return
            with patch("mheel.satellite_review.credentials", side_effect=RuntimeError("Offline replay only")):
                coverage = build_satellite_review(config, root, archive_batch={**batch, "rows": rows})
            if len(coverage) != 1 or coverage[0]["status"] != "complete":
                raise ValueError("Final replay did not validate every scene")
            tif = source / f"{segment}_{quarter}.tif"
            with rasterio.open(tif) as raster:
                if raster.count != 3 or raster.crs is None:
                    raise ValueError("Composite grid failed verification")
                raster.read()
            sources = json.loads((source / f"{segment}_{quarter}_sources.json").read_text())
            if set(sources["scene_ids"]) != required or sources["composite_sha256"] != sha256(tif):
                raise ValueError("Composite provenance failed verification")
            _write_checkpoint(base, corridor, quarter, coverage)
            queue[f"{corridor}/{quarter}"] = "complete"
            write_json(queue_path, queue)
            snapshot(valid, complete=True)
            status("complete")
        except Exception as exc:
            valid = checkpoints()
            if len(valid) != last_snapshot:
                snapshot(valid)
            if "queue" in locals():
                queue[f"{corridor}/{quarter}"] = "retryable_partial_or_failed"
                write_json(queue_path, queue)
            status("blocked", blocker=type(exc).__name__)
            raise


if __name__ == "__main__":
    main()
