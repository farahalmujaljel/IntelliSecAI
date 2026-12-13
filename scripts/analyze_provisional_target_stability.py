"""Measure provisional coverage and temporal stability on real Salwa crops.

This diagnostic never approves or freezes the mapping rule. It uses the current
default spectral rule only to expose sensitivity and repeat-observation noise.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from mheel.imagery import provisional_sand_rule, quarterly_median
from mheel.io import sha256, write_csv, write_json


BASE = Path("outputs/satellite/bounded_archive_review/ahsa_salwa-s0001")
OUT = Path("outputs/review/target_validation_provisional")
QUARTERS = ("2021Q1", "2021Q2", "2021Q3")
THRESHOLDS = (0.70, 0.80, 0.90, 0.95)


def classify(bands: np.ndarray, valid: np.ndarray) -> float | None:
    classes = provisional_sand_rule(*bands, valid)
    denominator = int(classes["sand"].sum() + classes["non_sand"].sum())
    return None if denominator == 0 else 100.0 * int(classes["sand"].sum()) / denominator


def read_coverage(path):
    with path.open(newline="") as handle:
        return next(csv.DictReader(handle))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--segment", default="ahsa_salwa-s0001")
    parser.add_argument("--quarters", nargs="+", default=QUARTERS)
    args = parser.parse_args()
    base = BASE.parent / args.segment
    out = OUT if args.segment == "ahsa_salwa-s0001" and tuple(args.quarters) == QUARTERS else OUT / args.segment
    quarters = args.quarters
    out.mkdir(parents=True, exist_ok=True)
    observations = []
    composites = {}
    coverage_rows = {}
    repeats = {}
    for quarter in quarters:
        directory = base / quarter
        coverage = read_coverage(directory / "coverage.csv")
        coverage_rows[quarter] = coverage
        buffer_pixels = int(coverage["buffer_pixels"])
        crop_bands, crop_masks = [], []
        for crop in sorted((directory / "crops").glob("*.npz")):
            with np.load(crop) as item:
                bands = item["bands"]
                valid = item["valid"].astype(bool)
            crop_bands.append(bands)
            crop_masks.append(valid)
            observations.append({
                "segment_id": args.segment, "quarter": quarter,
                "scene_id": crop.stem, "valid_pixel_count": int(valid.sum()),
                "eligible_buffer_pixel_count": buffer_pixels,
                "valid_coverage_pct": 100.0 * valid.sum() / buffer_pixels,
                "provisional_sand_cover_pct": classify(bands, valid),
                "crop_sha256": sha256(crop), "mapping_status": "provisional_unapproved",
            })
        bands = np.stack([quarterly_median([item[index] for item in crop_bands], crop_masks)[0]
                          for index in range(3)])
        valid = np.any(crop_masks, axis=0)
        composites[quarter] = (bands, valid)
        if coverage["status"] == "complete" and len(crop_bands) == int(coverage["scenes_expected"]):
            # Interleave acquisitions in date order to give both halves comparable seasonal support.
            order = sorted(range(len(crop_bands)), key=lambda index: (
                observations[-len(crop_bands) + index]["scene_id"][11:26]))
            repeats[quarter] = []
            for parity in (0, 1):
                indices = order[parity::2]
                masks = [crop_masks[index] for index in indices]
                repeat = np.stack([quarterly_median([crop_bands[index][band] for index in indices], masks)[0]
                                   for band in range(3)])
                repeats[quarter].append((repeat, np.any(masks, axis=0), len(indices)))

    comparisons = []
    for first, second in zip(quarters, quarters[1:]):
        if first not in repeats or second not in repeats:
            continue
        halves = repeats[first] + repeats[second]
        common = np.logical_and.reduce([mask for _, mask, _ in halves])
        estimates = [classify(bands, common) for bands, _, _ in halves]
        if not common.any():
            continue
        comparisons.append(dict(from_quarter=first, to_quarter=second,
                                counts=[count for _, _, count in halves],
                                common_pixels=int(common.sum()),
                                common_coverage_pct=100 * common.sum() / int(coverage_rows[first]["buffer_pixels"]),
                                half_estimates_pct=estimates,
                                within_quarter_signed_pp=[estimates[1]-estimates[0], estimates[3]-estimates[2]],
                                between_quarter_full_composite_pp=classify(composites[second][0], common) -
                                classify(composites[first][0], common)))
    write_json(out / "complete_quarter_repeats.json", {
        "method": "Alternating acquisition dates form disjoint halves. All estimates use the intersection of all four masks.",
        "status": "provisional split-half diagnostic; one split per pair does not estimate a confidence interval",
        "comparisons": comparisons,
    })

    write_csv(out / "scene_measurements.csv", observations, list(observations[0]))
    quarter_rows = []
    for quarter in quarters:
        subset = [r for r in observations if r["quarter"] == quarter and r["provisional_sand_cover_pct"] is not None]
        bands, valid = composites[quarter]
        values = np.array([r["provisional_sand_cover_pct"] for r in subset], dtype=float)
        quarter_rows.append({
            "segment_id": args.segment, "quarter": quarter,
            "composite_status": ("complete" if len(subset) == int(coverage_rows[quarter]["scenes_expected"])
                                 else f"partial_checkpoint_{len(subset)}_of_{coverage_rows[quarter]['scenes_expected']}"),
            "scene_count": len(subset), "composite_valid_pixel_count": int(valid.sum()),
            "composite_valid_coverage_pct": 100.0 * valid.sum() / int(coverage_rows[quarter]["buffer_pixels"]),
            "provisional_composite_sand_cover_pct": classify(bands, valid),
            "within_quarter_scene_mean_pct": float(values.mean()) if len(values) else "",
            "within_quarter_scene_sd_pp": float(values.std(ddof=1)) if len(values) > 1 else "",
            "within_quarter_scene_range_pp": float(values.max() - values.min()) if len(values) else "",
            "mapping_status": "provisional_unapproved",
        })
    write_csv(out / "quarter_stability.csv", quarter_rows, list(quarter_rows[0]))

    sensitivity = []
    for threshold in THRESHOLDS:
        retained = [r for r in quarter_rows if r["composite_valid_coverage_pct"] >= 100 * threshold]
        sensitivity.append({
            "minimum_valid_coverage_pct": int(100 * threshold),
            "observations_available": len(quarter_rows), "observations_retained": len(retained),
            "complete_composites_retained": sum(r["composite_status"] == "complete" for r in retained),
            "partial_composites_retained": sum(r["composite_status"] != "complete" for r in retained),
            "mean_within_quarter_scene_sd_pp": float(np.mean([r["within_quarter_scene_sd_pp"] for r in retained if r["within_quarter_scene_sd_pp"] != ""])) if any(r["within_quarter_scene_sd_pp"] != "" for r in retained) else "",
            "approval_status": "diagnostic_only_insufficient_support",
        })
    write_csv(out / "coverage_sensitivity.csv", sensitivity, list(sensitivity[0]))

    changes = []
    for first, second in zip(quarters, quarters[1:]):
        a, va = composites[first]
        b, vb = composites[second]
        common = va & vb
        ca = provisional_sand_rule(*a, common)["sand"]
        cb = provisional_sand_rule(*b, common)["sand"]
        first_pct = 100.0 * ca.sum() / common.sum() if common.any() else None
        second_pct = 100.0 * cb.sum() / common.sum() if common.any() else None
        changes.append({
            "segment_id": args.segment, "from_quarter": first, "to_quarter": second,
            "common_valid_pixel_count": int(common.sum()),
            "common_valid_fraction_of_union": float(common.sum() / (va | vb).sum()),
            "from_provisional_sand_pct_common_footprint": first_pct,
            "to_provisional_sand_pct_common_footprint": second_pct,
            "provisional_change_pp": None if first_pct is None else second_pct - first_pct,
            "interpretation_status": "unvalidated_mapping_do_not_interpret_as_sand_movement",
        })
    write_csv(out / "common_footprint_changes.csv", changes, list(changes[0]))
    write_json(out / "status.json", {
        "mapping_rule": {"name": "provisional_default_rule", "ndvi_max": 0.2,
                         "brightness_min": 0.12, "swir_min": 0.08,
                         "feature_order": ["B04_red", "B08_nir", "B11_swir16"],
                         "reflectance": "L2A BOA offset and quantification from product metadata"},
        "scl_valid_classes": [4, 5, 6, 7],
        "sand_fraction_denominator": "all valid observed pixels inside the 200 m road buffer",
        "coverage_denominator": "all eligible rasterized buffer pixels",
        "mapping_approved": False, "coverage_rule_approved": False,
        "repeatability_rule": "A between-quarter change is not treated as distinguishable when its absolute magnitude is no larger than the larger within-quarter scene standard deviation; this diagnostic rule is not approved for inference.",
        "reason": "The independent s0030 review has only one confirmed non-sand cell and no confirmed sand cells; three quarters from one segment cannot support a general threshold.",
    })
    print(f"wrote {len(observations)} scene measurements and {len(quarter_rows)} quarter diagnostics")


if __name__ == "__main__":
    main()
