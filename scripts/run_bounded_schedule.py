"""Run the staged archive queue and refresh the exploratory cohort after publication."""
from argparse import ArgumentParser
import json
import subprocess
import sys

from mheel.io import load_config, read_csv, sha256, write_json


def main():
    parser = ArgumentParser()
    parser.add_argument("--verify-scene", required=True, help="repository-relative uncached test checkpoint JSON")
    parser.add_argument("--limit", type=int, default=80)
    parser.add_argument("--segments", type=int, default=1, help="buffer count per quarter; values above one use shared scenes")
    args = parser.parse_args()
    if args.segments < 1:
        parser.error("--segments must be positive")
    config, root = load_config("configs/project.json")
    outputs = root / config["paths"]["outputs"]
    satellite = outputs / "satellite"
    checkpoint_path = root / args.verify_scene
    checkpoint = json.loads(checkpoint_path.read_text())
    audit = checkpoint["audit"]
    crop = root / audit["crop"]
    if (audit["status"] != "validated" or not 0 < audit["peak_stage_bytes"] <= 400 * 1024**2
            or sha256(crop) != checkpoint["crop_sha256"]):
        parser.error("uncached staging proof did not pass")
    for asset in audit["assets"].values():
        if asset.get("temporary_stage") and (root / asset["asset"]).exists():
            parser.error("verified staged assets have not been reclaimed")
    composite = checkpoint_path.parent.parent / "coverage.csv"
    if not composite.exists():
        parser.error("offline composite replay is required")
    status_path = satellite / "bounded_archive_queue.json"
    status = json.loads(status_path.read_text()) if status_path.exists() else {}
    command = [sys.executable, "-m", "mheel.cli"]
    for row in read_csv(satellite / "bounded_archive_schedule.csv")[:args.limit]:
        corridor, quarter = row["corridor_id"], row["quarter"]
        key = f"{corridor}/{quarter}"
        summary = satellite / "bounded_archive_review" / f"{corridor}_{quarter}_checkpoint.csv"
        def finished():
            return summary.exists() and sum(item["status"] == "complete" for item in read_csv(summary)) >= args.segments

        if status.get(key) == "complete" and finished():
            continue
        status[key] = "running"
        write_json(status_path, status)
        complete = finished()
        for _ in range(2):
            if complete:
                break
            options = ["--stage-mib", "400", "--segments", str(args.segments)]
            if args.segments > 1:
                options.append("--share-scenes")
            result = subprocess.run([*command, "satellite-archive-batch", corridor, quarter, *options], cwd=root)
            complete = result.returncode == 0 and finished()
        status[key] = "complete" if complete else "retryable_partial_or_failed"
        write_json(status_path, status)
        if complete:
            subprocess.run([*command, "build-targets", "--exploratory"], cwd=root, check=True)
            experiment = subprocess.run([*command, "exploratory-experiment"], cwd=root)
            if experiment.returncode == 0:
                base = outputs / "exploratory" / "real_targets"
                panel, split = base / "panel.csv", base / "matched_split.csv"
                run = base / "runs" / f"{sha256(panel)[:12]}-{sha256(split)[:12]}"
                subprocess.run([sys.executable, "scripts/verify_saved_experiment.py",
                                str(run), str(panel), str(split)], cwd=root, check=True)
            elif experiment.returncode != 2:
                raise RuntimeError("exploratory experiment failed")


if __name__ == "__main__":
    main()
