"""Rank catalogue- and weather-supported adjacent forecast opportunities."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import geopandas as gpd

from mheel.experiments import WEATHER_NUMERIC
from mheel.io import read_csv, write_csv, write_json
from mheel.panel import quarter_cutoff
from mheel.quarters import next_quarter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("benchmark", type=Path)
    args = parser.parse_args()
    benchmark = json.loads(args.benchmark.read_text())
    per_window = benchmark["range_payload_bytes"] / benchmark["exact_products"]
    satellite = Path("outputs/satellite")
    base = satellite / "archive_inventory"
    destination = Path("outputs/review/salwa_s0001_202208_spot_check")
    geometry = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m")
    assert len(geometry) == geometry.segment_id.nunique() == 789
    segments = set(geometry.segment_id)
    weather = defaultdict(set)
    for row in read_csv(Path("data/processed/weather_archive.csv")):
        origin = row["issue_quarter"]
        cutoff = quarter_cutoff(origin).isoformat()
        if (row["segment_id"] in segments and row["target_quarter"] == next_quarter(origin)
                and row["feature_cutoff_utc"] == cutoff and row["latest_observation_utc"] <= cutoff
                and all(row[field] for field in WEATHER_NUMERIC)):
            weather[row["corridor_id"], origin].add(row["segment_id"])
    complete = {(r["segment_id"], r["quarter"])
                for kind in ("archive_review", "bounded_archive_review")
                for path in (satellite / kind).glob("*/*/coverage.csv") for r in read_csv(path)
                if r["status"] == "complete" and int(r["scenes_validated"]) == int(r["scenes_expected"]) > 0}
    reporting, rankings = [], []
    for directory in sorted(base.iterdir()):
        if not directory.is_dir():
            continue
        corridor = directory.name
        coverage = {}
        scenes = {}
        for path in sorted(directory.glob("*.json")):
            catalog = json.loads(path.read_text())
            if catalog["summary"]["status"] != "catalogue_complete":
                continue
            coverage[path.stem] = {s for row in catalog["scenes"] for s in row["segment_ids"]} & segments
            scenes[path.stem] = {row["scene_id"] for row in catalog["scenes"]}
        rows = []
        for origin in sorted(coverage):
            target = next_quarter(origin)
            if target not in coverage:
                continue
            pair = coverage[origin] & coverage[target]
            supported = pair & weather[corridor, origin]
            prior = next((q for q in coverage if next_quarter(q) == origin), None)
            lags = supported & coverage.get(prior, set())
            row = dict(corridor=corridor, origin_quarter=origin, target_quarter=target,
                       origin_catalog_scenes=len(scenes[origin]), target_catalog_scenes=len(scenes[target]),
                       overlapping_catalog_segments=len(pair), with_cutoff_weather=len(supported),
                       with_catalog_lag_and_weather=len(lags),
                       complete_pairs=sum((s, origin) in complete and (s, target) in complete for s in pair),
                       quarter_matched_independent_reference_verified=0, eligible_now=0,
                       projected_lag_ready_upper_bound=len(lags))
            rows.append(row)
        # Compare one contiguous block of three target periods per corridor.
        windows = [rows[i:i+3] for i in range(len(rows)-2)
                   if all(a["target_quarter"] == b["origin_quarter"]
                          for a, b in zip(rows[i:i+2], rows[i+1:i+3]))]
        def priority(window):
            counts = [r["projected_lag_ready_upper_bound"] for r in window]
            return min(counts), sum(counts), window[-1]["target_quarter"]
        best = max(windows, key=priority)
        rankings.append(dict(corridor=corridor, first_origin=best[0]["origin_quarter"],
                             target_period_counts="; ".join(f"{r['target_quarter']}={r['projected_lag_ready_upper_bound']}"
                                                           for r in best),
                             min_projected_rows_per_period=priority(best)[0],
                             total_projected_rows=priority(best)[1],
                             verified_reference_periods=0, eligible_now=0))
        reporting.extend(rows)
    rankings.sort(key=lambda r: (r["min_projected_rows_per_period"], r["total_projected_rows"]), reverse=True)
    write_csv(destination / "corridor_readiness.csv", reporting, list(reporting[0]))
    write_csv(destination / "candidate_ranking.csv", rankings, list(rankings[0]))
    write_json(destination / "cohort_audit.json", dict(
        buffers=len(segments), eligible_now=0, eligible_target_periods=0,
        complete_segment_quarters=sorted(complete), verified_quarter_reference_matches=0,
        best_projected=rankings[0], near_term_pilot="ahsa_salwa-s0001 2021Q1 to 2021Q2",
        near_term_q2_required_scenes=35, near_term_q2_complete_native_cache_candidates=1,
        near_term_q2_hypothetical_b12_bytes_for_35_single_buffer_windows=round(35 * per_window),
        benchmark_bytes_per_b12_window=per_window,
        interpretation="Forecast upper bounds require successful compositing, validated mapping and coverage; adjacent quarters alone do not satisfy the paper split. B12-only byte estimate assumes comparable one-buffer COG windows and excludes other bands, requests and processing. No full-corridor time estimate is supported."))
    print(json.dumps(rankings))


if __name__ == "__main__":
    main()
