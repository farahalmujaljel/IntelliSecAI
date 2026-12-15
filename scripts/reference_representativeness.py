"""How representative is the reference set, and a probability sample to replace it.

    .venv/bin/python scripts/reference_representativeness.py
    .venv/bin/python scripts/reference_representativeness.py --exclude-csv <Farah's candidate_sites_georeferenced.csv>

Part 1 describes the six registered sites: independent sites versus labelled
cells, reference dates and seasons, surface classes, class balance by road,
the share of candidate cells excluded as uncertain and whether that exclusion
removed cells near the mapper threshold, and the spatial dependence of labels
and errors within sites.

Part 2 draws the first stage of a two-stage probability sample from the
screened segments that have a dated reference footprint within three days of a
catalogued Sentinel-2 scene. Previously used segments, and any segments in
--exclude-csv, are removed before the draw so that inclusion probabilities stay
exact. Strata are corridor x reference image date, so the sample spreads over
the separate dated images rather than many segments of one image. Stage 2
(cells inside each selected segment, stratified by the frozen candidate's map
class) is run after each segment is registered; its rule is recorded here.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.mapper_evaluation import design_effect  # noqa: E402
from mheel.reference_validation import spectral_features  # noqa: E402

BASE = ROOT / "outputs/review/reference_validation"
OUT = BASE / "representativeness"
SEED = 20261215
PER_CORRIDOR = 30
CELLS_PER_CLASS = 5
USED = {"ahsa_salwa": {10, 20, 30, 39, 41, 45, 50, 65, 73, 80, 120, 129, 140, 143},
        "batha_haradh": {20, 30, 40, 58, 59, 65, 75, 100, 122, 137, 150, 154, 188, 200, 235, 236, 248, 252, 254, 261}}
THRESHOLD = 0.505116656422615


def candidate_cells() -> pd.DataFrame:
    frames = []
    for site in sorted(p for p in (BASE / "sites").iterdir() if p.is_dir()):
        labels = pd.read_csv(site / "blind_labels.csv")
        with np.load(site / "sentinel.npz") as data:
            arrays = {k: data[k][labels.row.to_numpy(), labels.col.to_numpy()]
                      for k in ("blue", "green", "red", "nir", "swir16", "swir22")}
        features = spectral_features(arrays)
        labels["site"] = site.name
        labels["road"] = site.name.split("-")[0]
        labels["brightness"] = features["brightness"]
        labels["ndvi"] = features["ndvi"]
        frames.append(labels)
    return pd.concat(frames, ignore_index=True)


def part1(cells: pd.DataFrame, predictions: pd.DataFrame) -> dict:
    certain = cells[cells.binary_label != "uncertain"]
    near = lambda f: float((f.brightness.sub(THRESHOLD).abs() <= 0.02).mean())
    bg = predictions[predictions.mapper == "brightness_gap"]
    sites = {}
    for site, g in cells.groupby("site"):
        sites[site] = {"reference_date": g.reference_date.iloc[0], "candidate_cells": len(g),
                       "sand": int((g.binary_label == "sand").sum()),
                       "non_sand": int((g.binary_label == "non_sand").sum()),
                       "uncertain": int((g.binary_label == "uncertain").sum())}
    dates = pd.to_datetime(cells.groupby("site").reference_date.first())
    return {
        "independent_sites": int(cells.site.nunique()),
        "independent_reference_images": int(cells.reference_date.nunique()),
        "labelled_cells": len(certain),
        "candidate_cells": len(cells),
        "by_site": sites,
        "by_road": {r: {"sites": int(g.site.nunique()), "sand": int((g.binary_label == "sand").sum()),
                        "non_sand": int((g.binary_label == "non_sand").sum())} for r, g in cells.groupby("road")},
        "reference_years": sorted({d.year for d in dates}),
        "reference_quarters_covered": sorted({int(d.quarter) for d in dates}),
        "missing_quarters": sorted({1, 2, 3, 4} - {int(d.quarter) for d in dates}),
        "surface_classes_labelled": bg.surface.value_counts().to_dict(),
        "surface_classes_absent": ["sabkha_or_salt_flat", "bright_bare_soil", "rock_outcrop", "vegetation",
                                   "asphalt_carriageway_alone", "mixed_cells (excluded by design)"],
        "uncertain_exclusion": {
            "share_of_candidates_excluded": float((cells.binary_label == "uncertain").mean()),
            "share_within_0.02_of_threshold_certain": near(certain),
            "share_within_0.02_of_threshold_uncertain": near(cells[cells.binary_label == "uncertain"]),
            "brightness_median_certain": float(certain.brightness.median()),
            "brightness_median_uncertain": float(cells[cells.binary_label == "uncertain"].brightness.median()),
            "note": ("labelled cells are whole-envelope homogeneous surfaces; edges and mixed cells, where a "
                     "10 m classifier is least reliable, are excluded, so cell accuracy here overstates "
                     "accuracy over all buffer pixels"),
        },
        "spatial_dependence": {
            "label_sand": design_effect(certain, certain.binary_label == "sand"),
            "brightness_gap_error": design_effect(bg, bg.reference != bg.prediction),
        },
        "selection": ("sites chosen for fixed landmarks (interchanges, roadside compounds) and dated coverage; "
                      "built and paved surfaces are therefore over-represented relative to the corridors, and "
                      "segments without a landmark or without dated imagery could not be chosen"),
    }


def part2(exclude: set) -> tuple[pd.DataFrame, dict]:
    screen = pd.read_csv(BASE / "site_screen/dated_coverage.csv")
    frame = screen[screen.status == "candidate"].copy()
    frame["corridor_id"] = frame.segment_id.str.rsplit("-", n=1).str[0]
    frame["number"] = frame.segment_id.str[-4:].astype(int)
    used = frame.apply(lambda r: r.number in USED[r.corridor_id], axis=1)
    removed = frame[used | frame.segment_id.isin(exclude)]
    frame = frame[~(used | frame.segment_id.isin(exclude))]
    rng = np.random.default_rng(SEED)
    picks = []
    for corridor, g in frame.groupby("corridor_id"):
        strata = g.groupby("reference_date")
        sizes = strata.size()
        n = min(PER_CORRIDOR, len(g))
        # proportional allocation, at least one per image date, never more than the stratum holds
        alloc = np.maximum(1, np.floor(sizes / sizes.sum() * n)).astype(int).clip(upper=sizes)
        while alloc.sum() < n:
            room = (sizes - alloc)[sizes > alloc]
            alloc[room.idxmax()] += 1
        while alloc.sum() > n:
            alloc[alloc[alloc > 1].idxmax()] -= 1
        for date, h in strata:
            k = int(alloc[date])
            chosen = h.sample(n=k, random_state=int(rng.integers(0, 2**31 - 1)))
            for _, row in chosen.iterrows():
                picks.append({"segment_id": row.segment_id, "corridor_id": corridor, "stratum_reference_date": date,
                              "reference_source": row.reference_source, "sentinel_scene_id": row.sentinel_scene_id,
                              "sentinel_gap_days": row.sentinel_gap_days, "stratum_size": int(sizes[date]),
                              "stratum_sample": k, "inclusion_probability_stage1": k / int(sizes[date])})
    sample = pd.DataFrame(picks).sort_values(["corridor_id", "segment_id"])
    design = {
        "seed": SEED, "frame": "screened segments with one dated reference footprint covering the buffer, "
                               "reference date 2021-2025, catalogued Sentinel-2 scene within 3 days",
        "frame_size_after_exclusions": frame.groupby("corridor_id").size().to_dict(),
        "removed_before_draw": {"previously_used_or_excluded": removed.segment_id.tolist()},
        "stage1": {"unit": "segment (primary sampling unit)", "strata": "corridor x reference image date",
                   "allocation": f"{PER_CORRIDOR} per corridor, proportional to stratum size, at least one per date",
                   "selected": sample.groupby("corridor_id").size().to_dict()},
        "stage2": {"unit": "Sentinel-2 10 m cell whose whole shift envelope lies inside the buffer and has valid SCL",
                   "strata": "frozen brightness-gap map class (sand, non-sand) within the segment",
                   "sample": f"{CELLS_PER_CLASS} cells per class by simple random sampling (all if fewer), "
                             f"seed = {SEED} + segment number",
                   "inclusion_probability": "pi = pi_stage1 x (n_class / N_class) for the cell's class in its segment",
                   "labels": "blinded human labels with the four-way scheme; uncertain and unusable are kept and "
                             "reported, with accuracy bounds treating them as all-correct and all-wrong"},
        "estimation": "Horvitz-Thompson weighted confusion matrix with segments as clusters "
                      "(mheel.mapper_evaluation.weighted_accuracy); report per corridor and pooled",
        "planning_size": {
            "assumptions": "overall accuracy about 0.9; intra-segment correlation of errors 0.17 (six-site "
                           "estimate, itself uncertain); 10 cells per segment -> design effect about 2.5",
            "cells_for_se_0.03": int(np.ceil(0.9 * 0.1 / 0.03 ** 2 * 2.5)),
            "segments_for_se_0.03_per_corridor": int(np.ceil(0.9 * 0.1 / 0.03 ** 2 * 2.5 / 10)),
        },
        "status": ("first-stage draw is provisional until Farah's 60 annotation anchors are imported and "
                   "excluded with --exclude-csv; redraw then, and do not change the seed after seeing the result"),
    }
    return sample, design


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exclude-csv", help="CSV with a segment_id column to remove from the frame before the draw")
    a = ap.parse_args()
    exclude = set(pd.read_csv(a.exclude_csv).segment_id) if a.exclude_csv else set()
    predictions = pd.read_csv(BASE / "mapper_evaluation/technical/cell_predictions.csv")
    OUT.mkdir(parents=True, exist_ok=True)
    report = part1(candidate_cells(), predictions)
    sample, design = part2(exclude)
    screen = pd.read_csv(BASE / "site_screen/dated_coverage.csv")
    cand = screen[screen.status == "candidate"].copy()
    cand["corridor_id"] = cand.segment_id.str.rsplit("-", n=1).str[0]
    dates = pd.to_datetime(cand.reference_date)
    report["fresh_site_availability"] = {
        "screened": len(screen), "candidates": cand.groupby("corridor_id").size().to_dict(),
        "distinct_reference_images": cand.groupby("corridor_id").reference_date.nunique().to_dict(),
        "by_year": pd.crosstab(cand.corridor_id, dates.dt.year).to_dict("index"),
        "by_quarter": pd.crosstab(cand.corridor_id, dates.dt.quarter).to_dict("index"),
        "status_counts": screen.status.value_counts().to_dict(),
    }
    report["exclusions_applied"] = sorted(exclude)
    (OUT / "representativeness.json").write_text(json.dumps(report, indent=2, default=int) + "\n")
    sample.to_csv(OUT / "stage1_segments.csv", index=False)
    (OUT / "sampling_design.json").write_text(json.dumps(design, indent=2, default=int) + "\n")
    print(json.dumps({k: report[k] for k in ("independent_sites", "independent_reference_images", "labelled_cells",
                                             "missing_quarters", "uncertain_exclusion", "spatial_dependence")},
                     indent=1, default=int))
    print(design["stage1"]["selected"], design["planning_size"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
