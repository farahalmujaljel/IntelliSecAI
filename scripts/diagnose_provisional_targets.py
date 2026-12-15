"""Generate provisional sand-target diagnostics without changing approval state.

This reads only checksum-verified public-COG scene shards and writes a separate
diagnostic package. It intentionally does not write targets.csv, change the
configured mapper, or create an approval artifact.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from mheel.cog_archive import segment_grid
from mheel.imagery import DEFAULT_VALID_SCL, provisional_sand_rule, quarterly_median
from mheel.io import load_config, write_csv, write_json
from mheel.quarters import next_quarter


def percentile(values: np.ndarray, q: float) -> float | None:
    values = values[np.isfinite(values)]
    return None if not values.size else float(np.percentile(values, q))


def normalize(band: np.ndarray, valid: np.ndarray) -> np.ndarray:
    values = band[valid & np.isfinite(band)]
    if not values.size:
        return np.zeros_like(band, dtype=float)
    lo, hi = np.percentile(values, [2, 98])
    return np.clip((band - lo) / max(hi - lo, 1e-9), 0, 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/paper_2027.json")
    parser.add_argument("--output", default="outputs/review/target_validation_provisional/detailed_diagnostics")
    args = parser.parse_args()
    root = Path.cwd()
    config, _ = load_config(root / args.config)
    output = root / args.output
    output.mkdir(parents=True, exist_ok=True)
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id")
    rows: list[dict] = []
    arrays: dict[tuple[str, str], dict] = {}
    runs = sorted((root / "outputs/satellite/cog_archive_review/_runs").glob("*/*.json"))
    for run_path in runs:
        run = json.loads(run_path.read_text())
        corridor, quarter = run["corridor_id"], run["quarter"]
        window_dir = root / run["scene_windows"]
        inventory = json.loads((root / "outputs/satellite/archive_inventory" / corridor / f"{quarter}.json").read_text())
        by_segment: dict[str, list[str]] = defaultdict(list)
        for scene in inventory["scenes"]:
            for segment in scene["segment_ids"]:
                by_segment[segment].append(scene["scene_id"])
        audits = {item["scene_id"]: item for item in run["scenes"]}
        for segment, listed in sorted(by_segment.items()):
            if segment not in buffers.index:
                continue
            inside = segment_grid(buffers.geometry[segment])["inside"]
            stacks, masks = [], []
            substitution_count = 0
            for scene_id in listed:
                audit = audits.get(scene_id, {})
                if audit.get("status") != "validated":
                    continue
                shard = window_dir / f"{scene_id}.npz"
                if not shard.is_file():
                    continue
                with np.load(shard, allow_pickle=False) as data:
                    dn = data[f"{segment}__dn"].astype("float32")
                    scl = data[f"{segment}__scl"]
                assets = audit["assets"]
                reflectance = np.empty_like(dn, dtype="float32")
                for index, band in enumerate(("B04_10m", "B08_10m", "B11_20m")):
                    reflectance[index] = (dn[index] + assets[band]["boa_offset"]) / assets[band]["boa_quantification"]
                valid = inside & np.isin(scl, list(DEFAULT_VALID_SCL)) & (dn != 0).all(axis=0)
                stacks.append(reflectance)
                masks.append(valid)
                substitution_count += int(audit.get("processing_match") == "other_processing")
            if not stacks:
                continue
            bands = np.stack([quarterly_median([stack[index] for stack in stacks], masks)[0] for index in range(3)])
            valid = np.any(masks, axis=0) & inside & np.isfinite(bands).all(axis=0)
            classes = provisional_sand_rule(*bands, valid)
            sand, non_sand = classes["sand"], classes["non_sand"]
            valid_count = int(valid.sum())
            sand_count, non_sand_count = int(sand.sum()), int(non_sand.sum())
            feature_values = {
                "red": bands[0], "nir": bands[1], "swir": bands[2],
                "ndvi": classes["ndvi"], "brightness": classes["brightness"],
            }
            row = {
                "corridor_id": corridor, "segment_id": segment, "quarter": quarter,
                "status": run.get("complete", 0) == run.get("segments", 0) and "complete" or "partial",
                "scenes_expected": len(listed), "scenes_validated": len(stacks),
                "scenes_failed": len(listed) - len(stacks), "processing_substitutions": substitution_count,
                "buffer_pixels": int(inside.sum()), "valid_pixels": valid_count,
                "unknown_pixels": int(inside.sum() - valid_count),
                "valid_coverage_pct": 100 * valid_count / max(int(inside.sum()), 1),
                "sand_pixels": sand_count, "non_sand_pixels": non_sand_count,
                "sand_percent": 100 * sand_count / max(valid_count, 1),
            }
            for name, values in feature_values.items():
                selected = values[valid]
                row[f"{name}_mean"] = float(np.nanmean(selected))
                row[f"{name}_p05"] = percentile(selected, 5)
                row[f"{name}_p50"] = percentile(selected, 50)
                row[f"{name}_p95"] = percentile(selected, 95)
            row.update({
                "ndvi_pass_pct": 100 * float((valid & (classes["ndvi"] <= 0.2)).sum()) / max(valid_count, 1),
                "brightness_pass_pct": 100 * float((valid & (classes["brightness"] >= 0.12)).sum()) / max(valid_count, 1),
                "swir_pass_pct": 100 * float((valid & (bands[2] >= 0.08)).sum()) / max(valid_count, 1),
                "sand_rule_pass_pct": 100 * sand_count / max(valid_count, 1),
            })
            rows.append(row)
            arrays[(segment, quarter)] = {"bands": bands, "valid": valid, "sand": sand, "inside": inside}

    frame = pd.DataFrame(rows).sort_values(["corridor_id", "segment_id", "quarter"])
    if frame.empty:
        raise SystemExit("no validated COG segment-quarters available")
    frame["next_quarter_change_pp"] = np.nan
    frame["common_valid_change_pp"] = np.nan
    lookup = {(r.segment_id, r.quarter): r for r in frame.itertuples()}
    for item in frame.itertuples():
        key = (item.segment_id, next_quarter(item.quarter))
        other = lookup.get(key)
        if other is None:
            continue
        frame.loc[item.Index, "next_quarter_change_pp"] = abs(item.sand_percent - other.sand_percent)
        a, b = arrays[(item.segment_id, item.quarter)], arrays[key]
        common = a["valid"] & b["valid"] & a["inside"] & b["inside"]
        if common.any():
            ca = provisional_sand_rule(*a["bands"], common)["sand"]
            cb = provisional_sand_rule(*b["bands"], common)["sand"]
            frame.loc[item.Index, "common_valid_change_pp"] = 100 * abs(float(ca[common].mean()) - float(cb[common].mean()))

    write_csv(output / "segment_quarter_diagnostics.csv", frame.to_dict("records"), list(frame.columns))
    summary = {
        "status": "provisional_diagnostic_only",
        "mapper": {"ndvi_max": 0.2, "brightness_min": 0.12, "swir_min": 0.08, "valid_scl": sorted(DEFAULT_VALID_SCL)},
        "segment_quarters": len(frame),
        "corridors": frame.groupby("corridor_id").size().to_dict(),
        "sand_percent": {"mean": float(frame.sand_percent.mean()), "median": float(frame.sand_percent.median()),
                         "at_100_pct": int((frame.sand_percent >= 100).sum()),
                         "at_least_95_pct": int((frame.sand_percent >= 95).sum())},
        "unchanged_quarters_pct": float((frame.next_quarter_change_pp == 0).mean() * 100),
        "quarter_change_pp": {"median": float(frame.next_quarter_change_pp.dropna().median()),
                               "p90": float(frame.next_quarter_change_pp.dropna().quantile(.9))},
        "common_valid_change_pp": {"median": float(frame.common_valid_change_pp.dropna().median()),
                                    "p90": float(frame.common_valid_change_pp.dropna().quantile(.9))},
        "coverage": {str(x): int((frame.valid_coverage_pct >= x).sum()) for x in (50, 70, 80, 90, 95)},
        "processing_substitution_rows": int((frame.processing_substitutions > 0).sum()),
        "provisional_only_reason": "No independent labels, mapper approval, or coverage approval was created by this script.",
    }
    write_json(output / "summary.json", summary)

    plt.figure(figsize=(8, 5)); plt.hist(frame.sand_percent, bins=30); plt.xlabel("Provisional sand cover (%)"); plt.ylabel("Segment-quarters"); plt.title("Provisional target distribution"); plt.tight_layout(); plt.savefig(output / "sand_percent_histogram.png", dpi=180); plt.close()
    quarters = sorted(frame.quarter.unique())
    plt.figure(figsize=(max(8, len(quarters) * .7), 5)); frame.boxplot(column="sand_percent", by="quarter", rot=45); plt.suptitle(""); plt.title("Provisional sand cover by quarter"); plt.ylabel("Sand cover (%)"); plt.tight_layout(); plt.savefig(output / "sand_percent_boxplot.png", dpi=180); plt.close()
    pivot = frame.pivot_table(index="segment_id", columns="quarter", values="sand_percent")
    plt.figure(figsize=(max(8, len(pivot.columns) * .7), max(6, len(pivot) / 30))); plt.imshow(pivot, aspect="auto", vmin=0, vmax=100, cmap="YlOrBr"); plt.colorbar(label="Sand cover (%)"); plt.xticks(range(len(pivot.columns)), pivot.columns, rotation=45, ha="right"); plt.yticks([]); plt.title("Provisional sand-cover heatmap"); plt.tight_layout(); plt.savefig(output / "sand_percent_heatmap.png", dpi=180); plt.close()
    for name, label in (("ndvi", "NDVI"), ("brightness", "Brightness"), ("swir", "SWIR reflectance")):
        plt.figure(figsize=(8, 5));
        for quarter, group in frame.groupby("quarter"):
            plt.hist(group[f"{name}_mean"], bins=25, alpha=.35, label=quarter)
        plt.xlabel(label + " (segment-quarter mean)"); plt.ylabel("Count"); plt.legend(ncol=4, fontsize=7); plt.tight_layout(); plt.savefig(output / f"{name}_distribution.png", dpi=180); plt.close()
    geometry = buffers.loc[buffers.index.intersection(frame.segment_id.unique())].copy()
    sat = frame.groupby("segment_id").sand_percent.mean().rename("mean_sand_percent")
    geometry = geometry.join(sat)
    ax = geometry.plot(column="mean_sand_percent", cmap="YlOrBr", vmin=0, vmax=100, legend=True, figsize=(10, 8), linewidth=.2)
    ax.set_axis_off(); ax.set_title("Mean provisional sand cover by segment (diagnostic only)"); plt.tight_layout(); plt.savefig(output / "saturation_spatial_map.png", dpi=180); plt.close()
    examples = pd.concat([frame.nsmallest(3, "sand_percent"), frame.nlargest(3, "sand_percent")]).drop_duplicates(["segment_id", "quarter"])
    write_csv(output / "saturation_examples.csv", examples.to_dict("records"), list(examples.columns))
    write_json(output / "README.json", {"status": "provisional diagnostic package", "files": sorted(p.name for p in output.iterdir()), "notes": ["No labels or approvals were fabricated.", "Partial composites remain flagged and are not promoted to approved targets."]})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
