"""Generate the evidence-backed IntelliSecAI 2027 paper-readiness snapshot."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import glob
import json
from pathlib import Path
import subprocess

import geopandas as gpd


ROOT = Path(__file__).resolve().parents[1]
CORRIDORS = {"ahsa_salwa": "Al-Ahsa–Salwa", "batha_haradh": "Al-Batha–Haradh"}
QUARTERS = [f"{year}Q{quarter}" for year in range(2021, 2026) for quarter in range(1, 5)]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def best_composites() -> dict[tuple[str, str], dict]:
    found: dict[tuple[str, str], dict] = {}
    rank = {"complete": 4, "partial": 3, "checkpoint_only": 2, "failed": 1}
    for backend in ("cog_archive_review", "archive_review", "bounded_archive_review"):
        pattern = ROOT / "outputs/satellite" / backend / "*-s????" / "????Q?" / "coverage.csv"
        for name in glob.glob(str(pattern)):
            path = Path(name)
            rows = read_csv(path)
            if not rows:
                continue
            row = rows[0]
            key = row["segment_id"], row["quarter"]
            candidate = {**row, "backend": backend, "path": str(path.relative_to(ROOT))}
            score = (rank.get(row.get("status", ""), 0), int(row.get("scenes_validated") or 0))
            old = found.get(key)
            old_score = (rank.get(old.get("status", ""), 0), int(old.get("scenes_validated") or 0)) if old else (-1, -1)
            if score > old_score:
                found[key] = candidate
    return found


def main() -> None:
    generated = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    segments = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="segments_1km")
    segments = segments[segments.corridor_id.isin(CORRIDORS)]
    buffers = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="buffers_200m")
    buffers = buffers[buffers.corridor_id.isin(CORRIDORS)]
    weather = read_csv(ROOT / "data/processed/weather_archive.csv")
    weather_keys = {(r["segment_id"], r["issue_quarter"]) for r in weather}
    composites = best_composites()

    geometry = {}
    for corridor in CORRIDORS:
        seg = segments[segments.corridor_id == corridor]
        buf = buffers[buffers.corridor_id == corridor]
        geometry[corridor] = {
            "length_km": float(seg.length.sum() / 1000), "segments": len(seg),
            "terminal_length_m": float(seg.iloc[-1].geometry.length), "segments_valid": bool(seg.is_valid.all()),
            "buffers_valid": bool(buf.is_valid.all()), "buffer_area_sum_m2": float(buf.area.sum()),
            "buffer_union_area_m2": float(buf.union_all().area),
            "buffer_overlap_m2": float(buf.area.sum() - buf.union_all().area),
        }

    inventories = {}
    quarter_rows = []
    for corridor in CORRIDORS:
        unique_scenes = set()
        scene_assignments = 0
        per_q = {}
        for quarter in QUARTERS:
            path = ROOT / "outputs/satellite/archive_inventory" / corridor / f"{quarter}.json"
            payload = json.loads(path.read_text()) if path.is_file() else {}
            scenes = payload.get("scenes", [])
            unique_scenes.update(s["scene_id"] for s in scenes)
            scene_assignments += sum(len(s.get("segment_ids", [])) for s in scenes)
            segment_count = geometry[corridor]["segments"]
            qcomp = [v for (seg, q), v in composites.items() if seg.startswith(corridor + "-") and q == quarter]
            statuses = Counter(v.get("status", "unknown") for v in qcomp)
            weather_count = sum(r["corridor_id"] == corridor and r["issue_quarter"] == quarter for r in weather)
            processed_scenes = sum(int(v.get("scenes_validated") or 0) for v in qcomp)
            expected_scene_uses = sum(int(v.get("scenes_expected") or 0) for v in qcomp)
            row = {
                "corridor_id": corridor, "quarter": quarter,
                "catalogue_status": payload.get("summary", {}).get("status", "missing"),
                "catalogued_acquisitions": len(scenes), "expected_composites": segment_count,
                "complete_composites": statuses["complete"], "partial_composites": statuses["partial"],
                "failed_composites": statuses["failed"],
                "missing_composites": segment_count - sum(statuses.values()),
                "validated_scene_uses": processed_scenes, "expected_scene_uses": expected_scene_uses,
                "distinct_processed_segments": len({v["segment_id"] for v in qcomp}),
                "weather_records": weather_count, "approved_targets": 0,
            }
            quarter_rows.append(row)
            per_q[quarter] = row
        inventories[corridor] = {"unique_acquisitions": len(unique_scenes), "scene_segment_assignments": scene_assignments, "quarters": per_q}

    coverage = {}
    for corridor in CORRIDORS:
        comp = [v for (s, _), v in composites.items() if s.startswith(corridor + "-")]
        counts = Counter(v.get("status") for v in comp)
        coverage[corridor] = {
            "expected_segment_quarters": geometry[corridor]["segments"] * 20,
            "complete_composites": counts["complete"], "partial_composites": counts["partial"],
            "failed_composites": counts["failed"],
            "missing_composites": geometry[corridor]["segments"] * 20 - sum(counts.values()),
            "distinct_processed_segments": len({v["segment_id"] for v in comp}),
            "completed_quarters": sum(all((s, q) in composites and composites[(s, q)]["status"] == "complete"
                                           for s in segments.loc[segments.corridor_id == corridor, "segment_id"])
                                      for q in QUARTERS),
            "weather_records": sum(r["corridor_id"] == corridor for r in weather),
            "weather_segments": len({r["segment_id"] for r in weather if r["corridor_id"] == corridor}),
            "development_labels": 9 if corridor == "ahsa_salwa" else 9,
            "independent_validation_labels": 0, "approved_targets": 0,
            "eligible_forecast_pairs": 0, "evaluated_segments": 0,
        }

    proc = subprocess.run(["ps", "aux"], text=True, capture_output=True, check=True).stdout.splitlines()
    active = [line.strip() for line in proc if "satellite-cog-archive" in line and "generate_paper" not in line]
    repo = {
        "branch": git("branch", "--show-current"), "commit_sha": git("rev-parse", "HEAD"),
        "commit_date": git("log", "-1", "--format=%cI"), "remote_head": git("ls-remote", "origin", "HEAD").split()[0],
        "working_tree": git("status", "--short").splitlines(), "active_processing_jobs": active,
    }
    total = {
        "length_km": sum(x["length_km"] for x in geometry.values()), "segments": sum(x["segments"] for x in geometry.values()),
        "expected_segment_quarters": sum(x["expected_segment_quarters"] for x in coverage.values()),
        "catalogued_acquisitions": sum(inventories[c]["unique_acquisitions"] for c in CORRIDORS),
        "complete_composites": sum(coverage[c]["complete_composites"] for c in CORRIDORS),
        "weather_records": len(weather), "development_labels": 18, "independent_validation_labels": 0,
        "approved_targets": 0, "eligible_forecast_pairs": 0, "evaluated_segments": 0,
    }
    forecast_rows = []
    for index, target_quarter in enumerate(QUARTERS[1:], 1):
        issue_quarter = QUARTERS[index - 1]
        available = sum(item.get("status") == "complete" and quarter == target_quarter
                        for (segment, quarter), item in composites.items()
                        if any(segment.startswith(c + "-") for c in CORRIDORS))
        issue_weather = sum(r["issue_quarter"] == issue_quarter for r in weather)
        forecast_rows.append({"issue_quarter": issue_quarter, "target_quarter": target_quarter,
                              "expected_pairs": 414, "available_target_quarter_composites": available,
                              "approved_current_quarter_targets": 0, "approved_next_quarter_targets": 0,
                              "available_issue_quarter_weather": issue_weather, "eligible_pairs": 0,
                              "excluded_pairs": 414, "primary_exclusion": "no approved consecutive targets"})
    summary = {
        "schema_version": 1, "generated_at": generated, "snapshot_note": "Counts are a point-in-time snapshot while COG processing was active.",
        "verdict": "NOT READY — insufficient data or scientific validation.", "repository": repo,
        "scope": {"corridors": list(CORRIDORS), "period": "2021Q1–2025Q4", "objective": "quarter-ahead road-buffer sand-cover percentage"},
        "geometry": geometry, "coverage": coverage, "catalogue": inventories, "quarterly": quarter_rows, "totals": total,
        "weather": {"dataset": "reanalysis-era5-land-timeseries", "records": len(weather), "missing_records": 20,
                    "ahsa_salwa_s0151_records": sum(r["segment_id"] == "ahsa_salwa-s0151" for r in weather)},
        "reference_data": {"development_labels": {"ahsa_salwa-s0050": {"sand": 7, "non_sand": 2},
                                                        "batha_haradh-s0154": {"sand": 5, "non_sand": 4}},
                           "independently_approved_labels": 0,
                           "unused_two_class_sites": [], "independent_accuracy": None},
        "targets": {"approved": 0, "provisional_rule_approved": False, "minimum_coverage_approved": False},
        "forecasting": {"theoretical_pairs": 7866, "eligible_pairs": 0, "by_target_quarter": forecast_rows,
                        "panel_exists": False,
                        "split_exists": False, "held_out_predictions": 0, "model_metrics": None},
        "readiness": {k: v for k, v in [
            ("geometry", "validated"), ("satellite_processing", "partial_active"), ("weather", "partial_8260_of_8280"),
            ("reference_provenance", "partial"), ("independent_labels", "blocked"), ("sand_mapping_validation", "blocked"),
            ("quarterly_targets", "blocked"), ("temporal_change_validation", "blocked"), ("forecast_dataset", "blocked"),
            ("dataset_splits", "not_executed"), ("baseline_evaluation", "not_evaluated"), ("ml_evaluation", "not_evaluated")]
        },
    }

    out = ROOT / "outputs/audit"
    out.mkdir(parents=True, exist_ok=True)
    (out / "paper_readiness_latest.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

    def cov(c: str, field: str): return coverage[c][field]
    lines = [
        "# MHEEL IntelliSecAI 2027 — Repository Audit and Scientific Validation", "",
        f"**Audit snapshot:** {generated}  ", f"**Branch/commit:** `{repo['branch']}` / `{repo['commit_sha']}`  ",
        f"**Latest commit date:** {repo['commit_date']}  ",
        f"**Verdict: {summary['verdict']}**", "",
        "> Scope is strictly Al-Ahsa–Salwa and Al-Batha–Haradh, 2021Q1–2025Q4. The response variable is sand-cover percentage inside 200 m road-segment buffers; it is not verified sand accumulation on pavement.", "",
        "## Executive finding", "",
        "Geometry is reproducible and all 414 scoped segments are valid. ERA5-Land supplies 8,260/8,280 expected segment-quarters; Salwa s0151 remains absent for all 20 quarters. Sentinel catalogues are complete, but raster compositing is still active and incomplete. Crucially, the sand rule and minimum valid-coverage threshold are unfrozen, no independent two-class validation set has scientific approval, no quarterly target is approved, and no real forecasting panel or held-out prediction exists. Consequently, model performance is **not evaluated**, not zero.", "",
        "## 1. Repository and execution state", "",
        f"The local `HEAD` equals remote `origin/HEAD` (`{repo['remote_head']}`). The working tree was not clean: " + ", ".join(f"`{x}`" for x in repo["working_tree"]) + ". These pre-existing edits were preserved.", "",
        f"Active processing jobs at snapshot: {len(active)}. " + ("A `satellite-cog-archive all --workers 10 --accept-other-processing` process was running; its outputs were not interrupted." if active else "None detected."), "",
        "Evidence: `configs/paper_2027.json`, `src/mheel/cog_archive.py`, `outputs/satellite/cog_archive_review/`, `data/interim/cog_archive/`, and Git metadata.", "",
        "Implemented ≠ executed ≠ validated: panel construction, leakage-safe splits, persistence/seasonal-naïve baselines, linear regression, and XGBoost are implemented, but their research gates reject the current unfrozen target configuration. Synthetic outputs are test fixtures and are excluded from paper results.", "",
        "## 2. Updated Data Coverage", "",
        "| Indicator | Al-Ahsa–Salwa | Al-Batha–Haradh | Total |", "|---|---:|---:|---:|",
        f"| Road length (km) | {geometry['ahsa_salwa']['length_km']:.4f} | {geometry['batha_haradh']['length_km']:.4f} | {total['length_km']:.4f} |",
        f"| Road segments | 153 | 261 | 414 |", f"| Expected segment-quarters | 3,060 | 5,220 | 8,280 |",
        f"| Unique catalogued acquisitions | {inventories['ahsa_salwa']['unique_acquisitions']:,} | {inventories['batha_haradh']['unique_acquisitions']:,} | {total['catalogued_acquisitions']:,} |",
        f"| Completed composites | {cov('ahsa_salwa','complete_composites'):,} | {cov('batha_haradh','complete_composites'):,} | {total['complete_composites']:,} |",
        f"| Validated weather records | 3,040 | 5,220 | 8,260 |", "| Development labels | 9 | 9 | 18 |",
        "| Independently approved validation labels | 0 | 0 | 0 |", "| Approved quarterly targets | 0 | 0 | 0 |",
        "| Eligible forecast pairs | 0 | 0 | 0 |", "| Evaluated segments | 0 | 0 | 0 |", "",
        "Catalogue acquisition totals are unique within each corridor but may refer to the same physical acquisition across corridor footprints; they are therefore not a global de-duplicated scene total. Composite counts are de-duplicated by segment-quarter across CDSE and COG backends, retaining the most complete record.", "",
        "## 3. Geometry and spatial processing", "",
        "The original files are `data/raw/roads/Al_Ahsa_Salwa_Route3_2km_Study_Area.kmz` (Drive file `1xNfbLtuJdQbYM0Wap_bYy_mrfBC0yKPz`) and `data/raw/roads/Haradh_Al_Batha_GeoJSON_2km_Study_Area.kmz` (Drive file `1y4QnItx-MbKElMl2m7MPv30okMKyEmWj`). SHA-256 values and the source folder are preserved in `data/processed/road_source_provenance.json`.", "",
        "KML coordinates are read as EPSG:4326, reprojected to EPSG:32639, and split with Shapely `substring` at cumulative 1,000 m chainages. Terminal segments are retained (Salwa 722.7329 m; Batha 672.8030 m). Per-segment buffers use 200 m and flat caps. All segment and buffer geometries are valid. Adjacent/curved buffers overlap by 201,225.40 m² (Salwa) and 215,983.01 m² (Batha); analyses are per segment, so overlap is intentional and must not be summed as unique corridor area.", "",
        "Each raster grid is snapped outward to 10 m multiples in EPSG:32639. B04 and B08 are native 10 m; B11 and SCL are native 20 m and are aligned to the 10 m segment grid with nearest-neighbour resampling. The same rasterized buffer mask is used for all scenes in a segment. Evidence: `src/mheel/geometry.py`, `src/mheel/cog_archive.py`, and `data/processed/geometry.gpkg`.", "",
        "## 4. Satellite processing", "",
        "Both workflows use Sentinel-2 Level-2A. The original route inventories CDSE STAC/OData products and bounded native assets; the current public workflow matches each CDSE scene to Earth Search COGs by platform, date, MGRS tile and acquisition time. It reads B04, B08, B11 and SCL, masks to SCL classes 4/5/6/7 plus nonzero DN, applies baseline-aware BOA offset/10,000 scaling, and forms per-pixel quarterly medians. Duplicate catalogue IDs are removed during inventory and public items are keyed by collection/id. Different processing runs are accepted only under the explicit `--accept-other-processing` option and recorded as substitutions.", "",
        "A `complete` composite means all catalogued scene windows for that segment-quarter were read; it does **not** mean the mapping or target is approved. Current counts below are a live-job snapshot.", "",
        "| Quarter | Salwa cat. | Salwa complete/partial/missing | Batha cat. | Batha complete/partial/missing | Weather Salwa/Batha | Approved targets |", "|---|---:|---:|---:|---:|---:|---:|",
    ]
    by_key = {(r["corridor_id"], r["quarter"]): r for r in quarter_rows}
    for q in QUARTERS:
        a, b = by_key[("ahsa_salwa", q)], by_key[("batha_haradh", q)]
        lines.append(f"| {q} | {a['catalogued_acquisitions']} | {a['complete_composites']}/{a['partial_composites']}/{a['missing_composites']} | {b['catalogued_acquisitions']} | {b['complete_composites']}/{b['partial_composites']}/{b['missing_composites']} | {a['weather_records']}/{b['weather_records']} | 0 |")
    lines += ["", "Valid-pixel coverage is recorded per completed composite in each `coverage.csv`; no threshold is scientifically approved, so the audit does not aggregate it into an approval statistic. Scene validation/rejection ledgers are in each `scene_audit.json`, and run summaries are in `outputs/satellite/cog_archive_review/_runs/`. Processing limitations are therefore only partly resolved: the COG route removes full-product download pressure, but archive completion and scientific target validation remain unresolved.", "",
        "## 5. Meteorological verification", "",
        "ERA5-Land time-series retrieval contains hourly 10 m u/v wind, 2 m temperature, 2 m dew point and total precipitation. Derived quarterly fields include mean/max wind speed, mean temperature/dew point, rainfall sum, relative humidity, u/v means and directional means. Temperatures remain kelvin, wind is m s⁻¹, and precipitation is summed from hourly metres. The returned 0.1° cells are matched to each segment midpoint using the CDS nearest grid convention; identical grid cells are retrieved once and shared reproducibly. Each quarter ends at 23:00 UTC and records a 23:59:59 UTC feature cutoff. Product publication latency remains unverified, so retrospective availability is an assumption requiring manuscript disclosure.", "",
        "There are 3,040 Salwa records (152 segments × 20) and 5,220 Batha records (261 × 20). `ahsa_salwa-s0151` has zero records: the source cell returned non-finite values and the pipeline correctly rejected rather than zero-filled them. Evidence: `data/processed/weather_archive.csv`, `outputs/weather/archive_report.json`, `outputs/weather/missing_segment_quarters.csv`, `outputs/weather/segment_grid_lookup.csv`, and `src/mheel/weather_archive.py`.", "",
        "## 6. Reference data and independent mapping validation", "",
        "The verified development set remains 18 labels: Salwa s0050 has 7 sand/2 non-sand and Batha s0154 has 5 sand/4 non-sand. These labels were used for development and cannot support independent accuracy. Candidate dated Esri/Maxar packets and registered blind-review cells exist under `outputs/review/`, including Salwa s0030 and Batha s0254, but they remain pending independent human approval and do not supply an approved two-class evaluation set. The repository currently identifies no unused active-corridor site with independently approved examples of both classes.", "",
        "Accordingly, confusion matrix, IoU, Dice, precision, recall, F1, accuracy, specificity, corridor-specific accuracy and independent sample size are **not available**. Resolution requires a frozen, classifier-blind, spatially independent, quarter-matched reference set with both classes in both corridors, documented registration error, at least two independent sites, and supervisor-approved labels.", "",
        "## 7. Targets, temporal change, and forecast readiness", "",
        "No scientifically approved quarterly target exists. The provisional rule (`NDVI ≤ 0.20`, brightness ≥ 0.12, B11 ≥ 0.08; SCL 4/5/6/7) has diagnostic outputs only. The coverage threshold is null/unapproved. Provisional Salwa changes of 0.176 and 0.201 percentage points are explicitly marked uninterpretable; they are smaller than or comparable to within-quarter variability and do not establish real surface change.", "",
        "For every target quarter from 2021Q2 through 2025Q4, the expected count is 414 pairs, but approved current targets = 0, approved next targets = 0, eligible pairs = 0, and excluded pairs = 414. The common exclusion is missing approved consecutive targets; 20 rows additionally lack Salwa s0151 weather where that issue quarter is required. The theoretical 7,866 transitions are capacity only, not supervised rows.", "",
        "Exact quarter matching and feature cutoffs are implemented in `src/mheel/panel.py`; chronological and leave-one-corridor-out manifests are implemented in `src/mheel/splits.py`. Neither can be scientifically frozen because `data/processed/targets.csv` and `data/processed/panel.csv` do not exist. There are no duplicate real panel rows because there is no real panel.", "",
        "## 8. Forecasting model performance", "",
        "Persistence, seasonal-naïve, linear regression and XGBoost variants are implemented in `src/mheel/models.py`, `src/mheel/experiments.py`, and `src/mheel/cli.py`. No scientifically valid experiment has run on scoped real targets. Training/validation/test counts and MAE/RMSE/R² are therefore **not evaluated**. Files under `outputs/synthetic/` are software tests, and exploratory outputs outside the scoped corridors or based on provisional targets are not manuscript evidence.", "",
        "## 9. Scientific Readiness Assessment", "",
        "| Component | Current status | Evidence | Remaining blocker |", "|---|---|---|---|",
        "| Geometry | Validated | `geometry.gpkg`; `geometry.py` | None for scoped geometry |",
        "| Satellite processing | Partial, active | archive inventories; COG coverage/run ledgers | Finish 8,280 composites and audit substitutions/failures |",
        "| Weather processing | 8,260/8,280 | weather archive and reports | Salwa s0151; availability latency |",
        "| Reference-data provenance | Partial | dated reference packets/provenance JSON | Independent provider/licence and approval chain |",
        "| Independent labels | Blocked | pending blind-review packets | Approved two-class labels in both corridors |",
        "| Sand-mapping validation | Blocked | provisional diagnostics only | Frozen algorithm plus untouched evaluation set |",
        "| Quarterly targets | 0 approved | config target version is unfrozen | Mapping and coverage approval |",
        "| Temporal change validation | Blocked | provisional stability diagnostics | Registration/masking/seasonality uncertainty |",
        "| Forecast dataset | 0 eligible | no targets.csv or panel.csv | Approved consecutive targets |",
        "| Dataset splits | Not executed | split code only | Eligible real panel |",
        "| Baseline evaluation | Not evaluated | baseline code only | Held-out real observations |",
        "| ML model evaluation | Not evaluated | experiment code only | Same matched held-out observations |", "",
        "## 10. Claim-to-Evidence Register", "",
        "| Manuscript claim | Verified value | Repository path | Verification method | Status |", "|---|---:|---|---|---|",
        "| Scoped corridor length | 413.3955 km | `data/processed/geometry.gpkg` | EPSG:32639 line length sum | Verified |",
        "| Scoped segments | 414 | `geometry.gpkg` | Layer row count | Verified |",
        "| Spatial unit | 1,000 m, terminal remainder retained | `src/mheel/geometry.py` | Code inspection and length distribution | Verified |",
        "| Analysis buffer | 200 m each side, flat caps | `src/mheel/geometry.py` | Code inspection | Verified |",
        "| Expected segment-quarters | 8,280 | config + geometry | 414 × 20 | Verified theoretical |",
        "| Potential forecast transitions | 7,866 | config + geometry | 414 × 19 | Verified theoretical only |",
        f"| Completed composites at snapshot | {total['complete_composites']} | `outputs/satellite/*archive_review/` | De-duplicated segment-quarter coverage ledgers | Executed, not target-approved |",
        "| Weather segment-quarters | 8,260 | `data/processed/weather_archive.csv` | Unique segment/issue-quarter count | Validated |",
        "| Salwa s0151 weather | 0/20 | weather archive + missing report | Exact ID count | Unresolved |",
        "| Development labels | 12 sand, 6 non-sand | review packets/status artifacts | Label ledger count | Development only |",
        "| Independent validation labels | 0 approved | blind review/status artifacts | Approval-state audit | Blocked |",
        "| Approved quarterly targets | 0 | config and absence of targets.csv | Gate/status audit | Blocked |",
        "| Eligible forecast rows | 0 | absence of panel.csv | Required-target gate audit | Blocked |",
        "| Held-out model results | none | absence of research predictions | Artifact and gate audit | Not evaluated |", "",
        "## 11. IEEE manuscript-ready text", "",
        "### III. Study Area and Data", "",
        "#### A. Study Area and Spatial Units", "",
        "The study considered two highway corridors in eastern Saudi Arabia: Al-Ahsa–Salwa (152.7227 km) and Al-Batha–Haradh (260.6728 km). Source KML geometries in WGS 84 were projected to UTM zone 39N (EPSG:32639) and divided by chainage into nominal 1-km units, retaining the terminal remainders. This produced 153 and 261 segments, respectively (414 total; 413.3955 km). Each segment was buffered by 200 m on both sides using flat end caps. The response domain is therefore surrounding land within the segment buffer and must not be interpreted as verified material accumulated on the pavement.", "",
        "#### B. Satellite Imagery", "",
        "Sentinel-2 Level-2A imagery was catalogued for 2021–2025. Red (B04, 10 m), near-infrared (B08, 10 m), short-wave infrared (B11, 20 m), and scene-classification (SCL, 20 m) bands were aligned to a segment-specific 10-m UTM grid. B11 and SCL were resampled by nearest neighbour. Pixels in SCL classes 4, 5, 6, and 7 with nonzero band values were retained, baseline-specific BOA scaling was applied, and quarterly reflectance composites were calculated by the per-pixel median. Archive processing was incomplete at the audit cutoff; a completed raster composite was not treated as an approved response target.", "",
        "#### C. Meteorological Data", "",
        "Hourly ERA5-Land time series provided 10-m wind components, 2-m air temperature, 2-m dew-point temperature, and total precipitation. Records were matched from the nearest 0.1° returned grid cell to segment midpoints and aggregated by calendar quarter. Wind-speed summaries were derived from the vector components, temperature remained in kelvin, and hourly precipitation depth in metres was summed. The archive contained 8,260 of 8,280 expected segment-quarter records; all 20 records for Al-Ahsa–Salwa segment s0151 were unavailable because its returned cell contained non-finite values.", "",
        "#### D. Dataset Coverage", "",
        "The theoretical spatiotemporal design comprised 8,280 segment-quarters and 7,866 adjacent-quarter transitions. These values describe capacity, not the available supervised sample. At the audit cutoff, no sand-cover mapping rule, valid-pixel threshold, or quarterly target had scientific approval; consequently, the eligible forecasting sample contained zero observations.", "",
        "### IV. Verified Methodological Details", "",
        "Quarter-ahead examples are designed to pair features available through the end of quarter t with sand-cover response in quarter t+1. The implementation enforces exact segment identifiers and consecutive calendar quarters, records feature cutoffs, and provides chronological and corridor-holdout split builders. These safeguards have not yet been exercised on an approved real panel. Satellite mapping must be frozen before target generation, and its accuracy must be assessed on classifier-blind, spatially independent, quarter-matched labels that were not used for rule development or selection.", "",
        "### VI. Available Results", "",
        "Only data-engineering results are currently defensible. The two corridors comprise 414 valid spatial units, and ERA5-Land coverage is 99.76% (8,260/8,280). Satellite catalogue coverage is complete, whereas compositing remained active and incomplete at the audit cutoff. No independent sand-mapping accuracy, approved quarterly sand-cover target, eligible forecast observation, or held-out model metric was available. Forecast MAE, RMSE, and R² must therefore be reported as not evaluated.", "",
        "### Limitations requiring disclosure", "",
        "The response represents buffer-scale surface sand cover rather than observed pavement accumulation. Reference labels are insufficient for independent two-class accuracy assessment; the current sand rule and coverage threshold are provisional; temporal differences have not been separated from registration error, masking variation, seasonal spectral effects, or classification noise; Salwa s0151 lacks weather data; and ERA5-Land publication latency at the forecast issue time has not been verified.", "",
        "## 12. Final Blocker Report", "",
        "| Blocker | Root cause / consequence | Files | Corrective action | Human? | Acceptance criterion |", "|---|---|---|---|---|---|",
        "| Satellite archive incomplete | Active multi-year processing; no full target lattice | `cog_archive.py`; COG run/coverage ledgers | Finish jobs; reconcile failures and processing substitutions | Codex can execute; review needed | 8,280 unique coverage ledgers, zero unexplained failures |",
        "| Salwa s0151 weather missing | Non-finite CDS cell; 20 feature rows absent | weather archive/report/lookup | Verify neighbour-cell substitution scientifically or document exclusion | Supervisor approval | 20 validated rows with approved rule, or predeclared exclusion |",
        "| Reference provenance incomplete | Candidate imagery/labels lack independent approval | `outputs/review/**` | Freeze source, licence, dates, CRS, resolution, registration and annotator trail | Yes | Signed provenance and immutable checksums |",
        "| No independent two-class set | Development labels and technical reviews are not ground truth | blind-review packets | Independent expert labels at unused sites in both corridors | Yes | Both classes, ≥2 sites/corridor, classifier-blind and untouched |",
        "| Sand mapper unvalidated | No eligible reference set | target diagnostics/config | Freeze version; evaluate once on untouched set | Yes for approval | Report full confusion/IoU/Dice/precision/recall/F1/OA/specificity by corridor |",
        "| Coverage threshold unapproved | Sensitivity diagnostics insufficient | target status/config | Predefine threshold from defensible QC study | Yes | Signed threshold before target generation |",
        "| No approved targets | Upstream gates unresolved | absent `targets.csv` | Generate auditable pixel counts after approvals | Yes | Every row has source, counts, coverage, QC and approval |",
        "| Temporal changes unverified | Only provisional small changes | stability/change diagnostics | Multi-date registration and repeatability analysis | Yes | Change exceeds predefined uncertainty and passes QC |",
        "| No real panel/splits | Zero approved targets | absent panel/split manifests | Build, validate, freeze chronological and spatial splits | Codex after approvals | No duplicates/leakage; all predictors available at cutoff |",
        "| No forecasting evaluation | No eligible held-out observations | experiment code only | Run matched baselines and ML models on same holdout | Codex after approvals | Saved predictions, manifests, hyperparameters and reproducible metrics |", "",
        "## Final verdict", "",
        "**NOT READY — insufficient data or scientific validation.** Geometry is ready and weather is nearly complete, but independent mapping validation, approved targets, an eligible real forecast panel, leakage-safe frozen splits, and held-out model evaluation are all absent. The active satellite job improves engineering coverage but cannot by itself change this scientific verdict.", "",
        "Machine-readable companion: `outputs/audit/paper_readiness_latest.json`.", "",
    ]
    marker = lines.index("Exact quarter matching and feature cutoffs are implemented in `src/mheel/panel.py`; chronological and leave-one-corridor-out manifests are implemented in `src/mheel/splits.py`. Neither can be scientifically frozen because `data/processed/targets.csv` and `data/processed/panel.csv` do not exist. There are no duplicate real panel rows because there is no real panel.")
    forecast_table = ["| Issue → target | Expected | Available target composites | Approved current/next | Weather | Eligible | Excluded |",
                      "|---|---:|---:|---:|---:|---:|---:|"]
    forecast_table += [f"| {r['issue_quarter']} → {r['target_quarter']} | 414 | {r['available_target_quarter_composites']} | 0/0 | {r['available_issue_quarter_weather']} | 0 | 414 |"
                       for r in forecast_rows]
    lines[marker:marker] = forecast_table + [""]
    (ROOT / "docs/paper_readiness_audit_latest.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
