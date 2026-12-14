"""Build the paper's segment-quarter readiness and resume manifests."""
from collections import Counter, defaultdict
import json

from .io import read_csv, write_csv, write_json
from .quarters import next_quarter, parse_quarter, quarters


FIELDS = [
    "corridor_id", "segment_id", "quarter", "catalogue_status",
    "expected_scenes", "available_scenes", "processed_scenes", "accepted_scenes",
    "composite_status", "weather_status", "target_status", "eligibility_status",
    "target_quarter", "exclusion_reasons",
]


def _coverage(root, outputs):
    found = {}
    for folder in ("cog_archive_review", "archive_review", "bounded_archive_review"):
        base = root / outputs / "satellite" / folder
        if not base.exists():
            continue
        for path in base.glob("*-s????/????Q?/coverage.csv"):
            rows = read_csv(path)
            if not rows:
                continue
            row = rows[0]
            key = (row["segment_id"], row["quarter"])
            candidate = {
                "status": row["status"],
                "processed": int(row["scenes_validated"]),
                "expected": int(row["scenes_expected"]),
            }
            current = found.get(key)
            if current is None or candidate["processed"] > current["processed"]:
                found[key] = candidate
        for directory in base.glob("*-s????/????Q?/crops"):
            segment, quarter = directory.parent.parent.name, directory.parent.name
            processed = 0
            for path in directory.glob("*.json"):
                payload = json.loads(path.read_text())
                if payload.get("audit", {}).get("status") == "validated":
                    processed += 1
            current = found.get((segment, quarter))
            if processed and (current is None or processed > current["processed"]):
                found[(segment, quarter)] = {
                    "status": current["status"] if current else "checkpoint_only",
                    "processed": processed,
                    "expected": current["expected"] if current else 0,
                }
    return found


def _previous_quarter(value):
    year, quarter = parse_quarter(value)
    return f"{year - (quarter == 1)}Q{4 if quarter == 1 else quarter - 1}"


def build_paper_audit(config, root):
    outputs = config["paths"]["outputs"]
    active = {item["id"] for item in config["corridors"]}
    geometry = root / "data/processed/geometry.gpkg"
    import geopandas as gpd
    segments = gpd.read_file(geometry, layer="segments_1km")
    segments = segments[segments.corridor_id.isin(active)]
    segment_ids = {key: sorted(group.segment_id) for key, group in segments.groupby("corridor_id")}

    weather = {(row["segment_id"], row["issue_quarter"])
               for row in read_csv(root / "data/processed/weather_archive.csv")}
    coverage = _coverage(root, outputs)
    period_quarters = quarters(int(config["archive"]["start"][:4]),
                               int(config["archive"]["end"][:4]))
    rows = []
    complete = set()
    for corridor in sorted(active):
        for quarter in period_quarters:
            path = root / outputs / "satellite" / "archive_inventory" / corridor / f"{quarter}.json"
            catalog = json.loads(path.read_text()) if path.exists() else {}
            summary = catalog.get("summary", {})
            by_segment = Counter(segment for scene in catalog.get("scenes", [])
                                 for segment in scene.get("segment_ids", []))
            for segment in segment_ids[corridor]:
                observed = coverage.get((segment, quarter), {})
                status = observed.get("status", "missing")
                if status == "complete":
                    complete.add((segment, quarter))
                target_status = ("provisional_mapping_unfrozen" if status == "complete"
                                 else "missing_complete_composite")
                rows.append({
                    "corridor_id": corridor,
                    "segment_id": segment,
                    "quarter": quarter,
                    "catalogue_status": summary.get("status", "missing"),
                    "expected_scenes": int(by_segment.get(segment, 0)),
                    "available_scenes": int(by_segment.get(segment, 0)),
                    "processed_scenes": int(observed.get("processed", 0)),
                    "accepted_scenes": int(observed.get("processed", 0)) if status == "complete" else 0,
                    "composite_status": status,
                    "weather_status": "available" if (segment, quarter) in weather else "missing",
                    "target_status": target_status,
                    "eligibility_status": "not_evaluated",
                    "target_quarter": next_quarter(quarter),
                    "exclusion_reasons": "",
                })

    eligible = Counter()
    for row in rows:
        issue = row["quarter"]
        reasons = []
        for label, quarter in (("lag", _previous_quarter(issue)), ("issue", issue),
                               ("target", row["target_quarter"])):
            if (row["segment_id"], quarter) not in complete:
                reasons.append(f"missing_approved_{label}_target")
        if row["weather_status"] != "available":
            reasons.append("missing_issue_weather")
        # A complete composite remains provisional until mapping and coverage are frozen.
        if not reasons:
            reasons.append("mapping_and_coverage_rules_unfrozen")
        row["eligibility_status"] = "excluded" if reasons else "eligible"
        row["exclusion_reasons"] = ";".join(reasons)
        if not reasons:
            eligible[(row["corridor_id"], row["target_quarter"])] += 1

    output = root / outputs / "paper_2027"
    write_csv(output / "segment_quarter_audit.csv", rows, FIELDS)
    errors = []
    seen_satellite_errors = set()
    for name in ("crop_attempt_audit.json", "scene_audit.json"):
        for path in (root / outputs / "satellite" / "bounded_archive_review").glob(
                f"*-s????/????Q?/{name}"):
            for error in json.loads(path.read_text()):
                key = (error.get("scene_id"), error.get("request_stage"), error.get("error_message"))
                if error.get("status") == "failed" and key not in seen_satellite_errors:
                    seen_satellite_errors.add(key)
                    errors.append({"path": str(path.relative_to(root)), **error})
    weather_report = root / outputs / "weather" / "archive_report.json"
    if weather_report.exists():
        for batch in json.loads(weather_report.read_text()).get("batches", []):
            if batch.get("status") == "failed":
                errors.append({"path": str(weather_report.relative_to(root)), **batch})
    priority_segment = "ahsa_salwa-s0001"
    resume_quarter = next((quarter for quarter in period_quarters
                           if coverage.get((priority_segment, quarter), {}).get("status") != "complete"),
                          period_quarters[-1])
    summary = {
        "scope": sorted(active),
        "segment_quarter_rows": len(rows),
        "complete_composites": sum(row["composite_status"] == "complete" for row in rows),
        "approved_targets": sum(row["target_status"] == "approved" for row in rows),
        "eligible_forecast_rows": sum(eligible.values()),
        "eligible_by_corridor_target_period": {
            f"{corridor}:{quarter}": count for (corridor, quarter), count in sorted(eligible.items())
        },
        "errors": errors,
        "next_resume_command": (
            ".venv/bin/mheel --config configs/paper_2027.json satellite-archive-batch "
            f"ahsa_salwa {resume_quarter} --stage-mib 400 --segments 1"
        ),
        "blocking_gate": (
            "Mapping and valid-coverage rules remain unfrozen pending an unused active-corridor "
            "two-class assessment site. Salwa s0151 weather is rejected because CDS returned "
            "only non-finite values. Satellite processing remains incomplete."
        ),
    }
    write_json(output / "resume_status.json", summary)
    return summary

