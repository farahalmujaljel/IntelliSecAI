"""Bounded segment-quarter jobs backed by the verified STAC inventory."""
from collections import defaultdict
from contextlib import ExitStack
from datetime import date
import fcntl
import json
import shutil

from .io import read_csv, sha256, write_csv, write_json
from .satellite_review import build_satellite_review


def _write_checkpoint(base, corridor, quarter, rows):
    if not rows:
        return
    path = base / f"{corridor}_{quarter}_checkpoint.csv"
    merged = {(row["segment_id"], row["quarter"]): row for row in read_csv(path)} if path.exists() else {}
    merged.update({(row["segment_id"], row["quarter"]): row for row in rows})
    write_csv(path, [merged[key] for key in sorted(merged)], list(rows[0]))


def run_archive_batch(config, root, corridor, quarter, *, segment_limit=1, scene_limit=None,
                      stage_bytes=None, checkpoint_only=False, share_scenes=False):
    output = root / config["paths"]["outputs"] / "satellite"
    catalog = json.loads((output / "archive_inventory" / corridor / f"{quarter}.json").read_text())
    if catalog["summary"]["status"] != "catalogue_complete":
        raise ValueError("requires a complete catalogue batch")
    by_segment = defaultdict(list)
    for scene in catalog["scenes"]:
        for segment in scene["segment_ids"]:
            by_segment[segment].append(scene)
    dates = tuple(date.fromisoformat(value[:10]).isoformat() for value in catalog["query"]["datetime"].split("/"))
    weather = read_csv(root / "data/processed/weather_archive.csv")
    from .experiments import WEATHER_NUMERIC
    weather_periods = defaultdict(set)
    for row in weather:
        if row["corridor_id"] == corridor and all(row.get(field, "") != "" for field in WEATHER_NUMERIC):
            weather_periods[row["segment_id"]].add(row["issue_quarter"])
    ordered = sorted(by_segment, key=lambda segment: (-len(weather_periods[segment]), segment))
    folder = "bounded_archive_review" if stage_bytes else "archive_review"
    write_json(output / folder / f"{corridor}_{quarter}_selection.json", {
        "rule": "prefer more validated weather quarters with all modeled features; tie by segment ID",
        "scope": "ordering only; all catalogue segments retained",
        "ordered_segments": [{"segment_id": segment, "weather_quarters": len(weather_periods[segment])}
                             for segment in ordered],
    })
    if share_scenes:
        if not stage_bytes or checkpoint_only or segment_limit < 2:
            raise ValueError("shared scene trial requires bounded staging and at least two segments")
        selected = ordered[:segment_limit]
        with ExitStack() as locks:
            for segment in sorted(selected):
                directory = output / folder / segment / quarter
                directory.mkdir(parents=True, exist_ok=True)
                lock = locks.enter_context((directory / ".writer.lock").open("a"))
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return 0
            return _shared_batch(config, root, output / folder, corridor, quarter, dates, selected,
                                 by_segment, scene_limit, stage_bytes)
    rows = []
    processed = 0
    for segment in ordered:
        scenes = by_segment[segment]
        path = output / folder / segment / quarter / "coverage.csv"
        if path.exists():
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
    _write_checkpoint(output / folder, corridor, quarter, rows)
    return processed


def _shared_batch(config, root, base, corridor, quarter, dates, segments, by_segment, scene_limit, budget):
    grouped = defaultdict(dict)
    ordered = {segment: sorted(by_segment[segment], key=lambda row: (row["acquisition_utc"], row["scene_id"]))
               for segment in segments}
    for segment, scenes in ordered.items():
        for scene in scenes[:scene_limit]:
            grouped[scene["scene_id"]][segment] = scene
    fanout = []
    for scene_id, members in grouped.items():
        stage = base / "_shared_stage" / corridor / quarter / scene_id
        verified = []
        for segment, scene in members.items():
            build_satellite_review(config, root, archive_batch={"segment": segment, "quarter": quarter,
                "dates": dates, "rows": [scene], "stage_bytes": budget, "shared_stage": stage,
                "checkpoint_only": True})
            crop = base / segment / quarter / "crops" / f"{scene_id}.npz"
            checkpoint = crop.with_suffix(".json")
            if checkpoint.is_file():
                payload = json.loads(checkpoint.read_text())
                if sha256(crop) == payload["crop_sha256"]:
                    verified.append(payload["audit"])
        reclaimed = 0
        if len(verified) == len(members):
            for path in {root / asset["asset"] for audit in verified for asset in audit["assets"].values()
                         if asset.get("temporary_stage")}:
                if path.parent == stage and path.is_file():
                    reclaimed += path.stat().st_size
                    path.unlink()
        fanout.append({"scene_id": scene_id, "segments_requested": len(members),
                       "verified_crops": len(verified), "stage_bytes_reclaimed": reclaimed})
        if len(verified) != len(members):
            break  # Do not accumulate another native product beside a retained failed stage.
    rows = []
    for segment, scenes in ordered.items():
        previous_path = base / segment / quarter / "coverage.csv"
        previous = read_csv(previous_path) if previous_path.exists() else []
        if previous and int(previous[0]["scenes_validated"]) > len(scenes[:scene_limit]):
            rows.extend(previous)
            continue
        if not all((base / segment / quarter / "crops" / f'{scene["scene_id"]}.json').is_file()
                   for scene in scenes[:scene_limit]):
            continue
        rows.extend(build_satellite_review(config, root, limit=scene_limit, archive_batch={
            "segment": segment, "quarter": quarter, "dates": dates, "rows": scenes, "stage_bytes": budget,
        }))
    write_json(base / f"{corridor}_{quarter}_fanout.json", fanout)
    _write_checkpoint(base, corridor, quarter, rows)
    return len(rows)
