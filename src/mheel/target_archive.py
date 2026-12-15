"""Build mapped targets from published, provenance-bound Sentinel-2 composites."""
import json
from collections import Counter, defaultdict
from datetime import datetime

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask

from .imagery import FROZEN_BRIGHTNESS_GAP, frozen_brightness_gap_rule, provisional_sand_rule
from .io import read_csv, sha256, write_csv, write_json
from .panel import assemble_panel, quarter_cutoff
from .quarters import next_quarter, parse_quarter
from .targets import apply_coverage_rule, sand_cover_percent


def build_targets(config, root, *, exploratory=False):
    target = config["target"]
    minimum = target["minimum_valid_coverage"]
    output = root / config["paths"]["outputs"]
    if not exploratory:
        approval = target.get("approval_artifact")
        if (minimum is None or target["version"].endswith("unfrozen") or not approval
                or not (root / approval).is_file() or not target.get("rule_parameters")):
            raise ValueError("approved mapping version, parameters, coverage and review artifact required")
        decision = json.loads((root / approval).read_text())
        for field in ("version", "rule_parameters", "minimum_valid_coverage"):
            if decision.get(field) != target[field]:
                raise ValueError(f"approval does not match configured {field}")
        labels = root / decision["reviewed_labels_artifact"]
        if sha256(labels) != decision["reviewed_labels_sha256"]:
            raise ValueError("reviewed label artifact checksum mismatch")
    version = "provisional_default_rule" if exploratory else target["version"]
    geometry = root / "data/processed/geometry.gpkg"
    buffers = gpd.read_file(geometry, layer="buffers_200m").set_index("segment_id")
    active = {entry["id"] for entry in config["corridors"]}
    buffers = buffers[buffers.corridor_id.isin(active)]
    satellite = output / "satellite"
    archive = satellite / "archive_review"
    sources = {}
    # Public-COG composites come first so an equally complete CDSE composite of
    # the same segment-quarter replaces them (equal ranks keep the later one).
    directories = [
        *sorted((satellite / "cog_archive_review").glob("*-s????/????Q?")),
        satellite / "exploratory_q2", *sorted(archive.glob("*/*")),
        *sorted((satellite / "bounded_archive_review").glob("*/*")),
        satellite / "reference_review",
    ]
    for directory in directories:
        coverage_path = directory / "coverage.csv"
        if not coverage_path.is_file():
            continue
        for row in read_csv(coverage_path):
            if row["segment_id"] not in buffers.index:
                continue
            complete = int(row["scenes_validated"]) == int(row["scenes_expected"]) and row.get("status") != "exploratory_single_scene"
            if not exploratory and not complete:
                continue
            key = (row["segment_id"], row["quarter"])
            rank = (complete, int(row["scenes_validated"]))
            if key not in sources or rank >= sources[key][0]:
                sources[key] = rank, directory, row
    pilot = []
    for run in ("abqaiq_persistence_2024", "abqaiq_persistence_2024_full_composites"):
        fallback = output / "exploratory" / run / "provenance.json"
        if fallback.exists():
            pilot.extend(json.loads(fallback.read_text())["quarters"])
    rows, lineage, rejected = [], {}, []
    asset_hashes = {}
    for (segment, quarter), (_, directory, coverage) in sorted(sources.items()):
        label = f"{segment}_{quarter}"
        path = directory / f"{label}.tif"
        manifest = directory / f"{label}_sources.json"
        try:
            if not path.is_file():
                raise ValueError("missing composite")
            digest = sha256(path)
            if manifest.exists():
                metadata = json.loads(manifest.read_text())
                if metadata["composite_sha256"] != digest:
                    raise ValueError("composite checksum mismatch")
                ids = metadata["scene_ids"]
                audit = json.loads((directory / "scene_audit.json").read_text())
                scenes = [entry for entry in audit if entry["status"] == "validated" and entry["scene_id"] in ids]
            else:
                matches = [entry for entry in pilot if entry["sha256"] == digest
                           and entry["composite"] == str(path.relative_to(root))]
                if not matches:
                    raise ValueError("missing composite provenance")
                scenes = matches[0]["scenes"]
            if len({scene["scene_id"] for scene in scenes}) != int(coverage["scenes_validated"]):
                raise ValueError("scene coverage and provenance disagree")
            year, season = parse_quarter(quarter)
            for scene in scenes:
                acquired = pd_timestamp(scene["acquisition_utc"])
                if acquired.year != year or (acquired.month - 1) // 3 + 1 != season:
                    raise ValueError("scene falls outside the mapped quarter")
                if scene.get("crop") and sha256(root / scene["crop"]) != scene["crop_sha256"]:
                    raise ValueError("lossless crop checksum mismatch")
                for asset in scene["assets"].values():
                    if asset.get("remote"):
                        # Public COG windows are read in place; the ledger keeps the
                        # URL and the mirror's file checksum instead of a local copy.
                        if not str(asset["asset"]).startswith("https://"):
                            raise ValueError("remote asset without an https source")
                        continue
                    name = asset["asset"]
                    if asset.get("temporary_stage") and scene.get("crop") and not (root / name).exists():
                        continue
                    if name not in asset_hashes:
                        asset_hashes[name] = sha256(root / name)
                    if asset_hashes[name] != asset["sha256"]:
                        raise ValueError("native asset checksum mismatch")
            selected = buffers.loc[[segment]]
            with rasterio.open(path) as raster:
                if raster.count != 3 or raster.crs is None or raster.crs.to_epsg() != 32639:
                    raise ValueError("invalid composite grid")
                polygon = selected.to_crs(raster.crs).geometry
                inside = geometry_mask(polygon, out_shape=raster.shape, transform=raster.transform, invert=True)
                bands = raster.read()
                valid = inside & np.isfinite(bands).all(axis=0)
                area = abs(raster.transform.a * raster.transform.e - raster.transform.b * raster.transform.d)
            if int(inside.sum()) != int(coverage["buffer_pixels"]) or int(valid.sum()) != int(coverage["observed_pixels"]):
                raise ValueError("raster coverage does not match published counts")
            classes = (frozen_brightness_gap_rule(*bands, valid) if exploratory else
                       provisional_sand_rule(*bands, valid, **target["rule_parameters"]))
            values = sand_cover_percent(float(area * classes["sand"].sum()),
                                        float(area * classes["non_sand"].sum()),
                                        float(area * (inside & ~valid).sum()))
            # Exploratory policy is intentionally separate from the scientific gate:
            # >=80% valid observed buffer coverage and at least four valid scenes.
            provisional_minimum = 0.80
            scene_count_ok = len(scenes) >= 4
            values = apply_coverage_rule(values, provisional_minimum if exploratory else minimum)
            if exploratory and not scene_count_ok:
                values["qa_status"] = "insufficient_scene_count"
            if not valid.any():
                values["qa_status"] = "insufficient_coverage"
            stamp = max(pd_timestamp(scene["acquisition_utc"]) for scene in scenes)
            if stamp > quarter_cutoff(quarter):
                raise ValueError("latest scene exceeds quarter cutoff")
            values = {name: "" if value is None else value for name, value in values.items()}
            rows.append({"corridor_id": selected.corridor_id.iloc[0], "segment_id": segment, "quarter": quarter,
                         "target_version": version, "latest_observation_utc": stamp.isoformat(),
                         "provenance_id": digest, "composite_status": "complete" if sources[(segment, quarter)][0][0] else "partial",
                         **values})
            lineage[digest] = {"composite": str(path.relative_to(root)), "sha256": digest,
                               "coverage": coverage, "scenes": scenes}
        except (ValueError, KeyError, OSError) as exc:
            rejected.append({"segment_id": segment, "quarter": quarter, "reason": str(exc)})
    base = output / ("exploratory/real_targets" if exploratory else "qa/targets")
    write_json(base / "target_manifest.json", {"target_version": version, "exploratory": exploratory,
               "target_provenance": "provisional_mapper_derived_sand_cover_not_human_validated" if exploratory else "approved",
               "mapper": "brightness_gap" if exploratory else target.get("version"),
               "brightness_threshold": FROZEN_BRIGHTNESS_GAP if exploratory else None,
               "provisional_policy": {"minimum_valid_coverage": 0.80, "minimum_valid_scenes": 4} if exploratory else None,
               "row_count": len(rows), "geometry_sha256": sha256(geometry), "lineage": lineage,
               "rejected": rejected, "approval_sha256": None if exploratory else sha256(root / approval)})
    destination = base / "targets.csv" if exploratory else root / config["paths"]["targets"]
    if rows:
        write_csv(destination, rows, list(rows[0]))
    if exploratory and rows:
        weather = read_csv(root / "data/processed/weather_archive.csv")
        panel = assemble_panel(rows, weather, version)
        for row in panel:
            row["data_status"] = "exploratory_real_provisional_mapping"
        fields = list(dict.fromkeys(field for row in panel for field in row))
        write_csv(base / "panel.csv", panel, fields)
        from .experiments import CORE_NUMERIC, WEATHER_NUMERIC
        from .splits import build_loco_manifests
        required = ["target_sand_percent", *CORE_NUMERIC, *WEATHER_NUMERIC]
        # Partial satellite composites remain in the exploratory table, outside training.
        complete = {(row["segment_id"], row["quarter"]) for row in rows
                    if row["composite_status"] == "complete" and row["qa_status"] == "eligible"}
        def previous(quarter):
            year, season = parse_quarter(quarter)
            return f"{year - 1}Q4" if season == 1 else f"{year}Q{season - 1}"

        eligible = [row for row in panel if all(row.get(field, "") != "" for field in required)
                    and all((row["segment_id"], quarter) in complete for quarter in
                            (previous(row["issue_quarter"]), row["issue_quarter"], row["target_quarter"]))]
        splits = build_loco_manifests(eligible, config)
        split_fields = ["fold", "held_out_corridor", "corridor_id", "segment_id", "issue_quarter",
                        "target_quarter", "role", "reason"]
        write_csv(base / "matched_split.csv", splits, split_fields)
        cohorts = {}
        unique_segments = {}
        for corridor in config["corridors"]:
            fold = "holdout_" + corridor["id"]
            cohorts[fold] = {role: sum(row["fold"] == fold and row["role"] == role for row in splits)
                             for role in ("train", "validation", "test")}
            unique_segments[fold] = {
                role: len({(row["corridor_id"], row["segment_id"]) for row in splits
                           if row["fold"] == fold and row["role"] == role})
                for role in ("train", "validation", "test")
            }
        seasons = [f"{year}Q{season}"
                   for year in range(int(config["archive"]["start"][:4]), int(config["archive"]["end"][:4]) + 1)
                   for season in range(1, 5)]
        archive_seasons = set(seasons)
        weather_keys = {(row["segment_id"], row["issue_quarter"]) for row in weather
                        if all(row.get(field, "") != "" for field in WEATHER_NUMERIC)}
        blockers = defaultdict(Counter)
        for held_out in config["corridors"]:
            holdout = held_out["id"]
            for segment, buffer in buffers.iterrows():
                for issue in seasons:
                    next_issue = next_quarter(issue)
                    if next_issue not in archive_seasons:
                        continue
                    year, _ = parse_quarter(next_issue)
                    if buffer.corridor_id == holdout:
                        role = "test" if year in config["splits"]["test_target_years"] else None
                    elif year in config["splits"]["train_target_years"]:
                        role = "train"
                    elif year in config["splits"]["validation_target_years"]:
                        role = "validation"
                    else:
                        role = None
                    if role is None:
                        continue
                    counter = blockers[(f"holdout_{holdout}", role)]
                    counter["candidate_rows"] += 1
                    for reason, period in (("lag", previous(issue)), ("issue", issue), ("target", next_issue)):
                        if (segment, period) not in complete:
                            counter[f"missing_complete_{reason}"] += 1
                    if (segment, issue) not in weather_keys:
                        counter["missing_issue_weather"] += 1
        write_json(base / "split_support.json", {"matched_rows": len(eligible), "required_fields": required,
                                                "composite_rule": "complete lag, issue and exact-next-quarter target",
                                                "blockers_can_overlap": True,
                                                "blockers": [{"fold": fold, "role": role, **counts}
                                                             for (fold, role), counts in sorted(blockers.items())],
                                                "folds": cohorts, "unique_segments_by_fold": unique_segments})
    return len(rows)


def pd_timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
