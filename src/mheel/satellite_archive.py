"""Bounded segment-quarter jobs backed by the verified STAC inventory."""
from collections import defaultdict
from datetime import date
import fcntl
import json
import shutil

from .io import write_csv
from .satellite_review import build_satellite_review


def run_archive_batch(config, root, corridor, quarter, *, segment_limit=1, scene_limit=None,
                      stage_bytes=None, checkpoint_only=False):
    output = root / config["paths"]["outputs"] / "satellite"
    catalog = json.loads((output / "archive_inventory" / corridor / f"{quarter}.json").read_text())
    if catalog["summary"]["status"] != "catalogue_complete":
        raise ValueError("requires a complete catalogue batch")
    by_segment = defaultdict(list)
    for scene in catalog["scenes"]:
        for segment in scene["segment_ids"]:
            by_segment[segment].append(scene)
    dates = tuple(date.fromisoformat(value[:10]).isoformat() for value in catalog["query"]["datetime"].split("/"))
    rows = []
    processed = 0
    for segment, scenes in sorted(by_segment.items()):
        folder = "bounded_archive_review" if stage_bytes else "archive_review"
        path = output / folder / segment / quarter / "coverage.csv"
        if path.exists():
            from .io import read_csv
            cached = read_csv(path)
            if cached and cached[0]["status"] == "complete":
                rows.extend(cached)
                continue
        if processed >= segment_limit or shutil.disk_usage(root).free < 8 * 1024**3:
            break
        path.parent.mkdir(parents=True, exist_ok=True)
        with (path.parent / ".writer.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                continue
            coverage = build_satellite_review(config, root, limit=scene_limit, archive_batch={
                "segment": segment, "quarter": quarter, "dates": dates,
                "rows": sorted(scenes, key=lambda row: (row["acquisition_utc"], row["scene_id"])),
                "stage_bytes": stage_bytes,
                "checkpoint_only": checkpoint_only,
            })
        rows.extend(coverage)
        processed += 1
    if rows:
        write_csv(output / folder / f"{corridor}_{quarter}_checkpoint.csv", rows, list(rows[0]))
    return processed
