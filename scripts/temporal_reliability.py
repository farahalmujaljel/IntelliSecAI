"""Temporal reliability and illumination diagnostics for the quarterly sand target.

Runs on every corridor-quarter with saved per-scene windows (the public-COG
archive's data/interim/cog_archive/<corridor>/<quarter>/), so it applies
unchanged to Farah's finalized 2022-2025 and Batha windows:

    .venv/bin/python scripts/temporal_reliability.py --quarters 2021Q1 2021Q2 2021Q3 2021Q4
    .venv/bin/python scripts/temporal_reliability.py --corridor batha_haradh          # all quarters present

For each segment-quarter it records, under the frozen brightness-gap rule and
the existing rule: sand percent; two disjoint within-quarter splits
(alternating scenes, and early versus late half); valid coverage; scene counts
by orbit and processing baseline; sand percent across a band of brightness
thresholds; sand percent with the composite shifted one pixel (a 10 m
registration error, an upper bound for Sentinel-2 co-registration); median
brightness of all pixels and of pixels within 10 m of the road centreline.
Per scene it records buffer-median brightness and Sun/view geometry from the
STAC item. The summary compares quarter-to-quarter changes with three
explicitly defined repeatability criteria, decomposes variance between and
within segments, and tests whether the quarter-to-quarter brightness shift is
uniform across surfaces, as an illumination effect would be.

Everything here is diagnostic. It changes no rule and approves no target.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from rasterio.features import geometry_mask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.cog_archive import segment_grid  # noqa: E402
from mheel.imagery import DEFAULT_VALID_SCL, provisional_sand_rule  # noqa: E402
from mheel.quarters import next_quarter  # noqa: E402

OUT = ROOT / "outputs/review/target_validation_provisional/temporal_reliability"
FROZEN = ROOT / "outputs/review/reference_validation/mapper_diagnostics/frozen_mappers.json"
THRESHOLDS = [0.475, 0.485, 0.495, 0.505116656422615, 0.515, 0.525, 0.535]
SEARCH = "https://earth-search.aws.element84.com/v1/search"
ITEM = re.compile(r"/(sentinel-2-(?:c1-)?l2a)/.+/([^/]+_L2A)/B04\.tif$")


def rule_settings() -> dict:
    frozen = json.loads(FROZEN.read_text())["mappers"]
    return {name: {k: frozen[name][k] for k in ("ndvi_max", "brightness_min", "swir_min")}
            for name in ("brightness_gap", "existing_rule")}


def composite(stacks: list[np.ndarray], masks: list[np.ndarray]) -> np.ndarray:
    data = np.stack([np.where(m, s, np.nan) for s, m in zip(stacks, masks)])  # scenes, bands, rows, cols
    with np.errstate(all="ignore"):
        return np.nanmedian(data, axis=0)


def sand_pct(bands: np.ndarray, valid: np.ndarray, rule: dict) -> float | None:
    if not valid.any():
        return None
    return 100.0 * provisional_sand_rule(bands[0], bands[1], bands[2], valid, **rule)["sand"].sum() / valid.sum()


def shifted(bands: np.ndarray, dy: int, dx: int) -> np.ndarray:
    out = np.full_like(bands, np.nan)
    rows, cols = bands.shape[1:]
    ys, yd = (slice(0, rows - dy), slice(dy, rows)) if dy >= 0 else (slice(-dy, rows), slice(0, rows + dy))
    xs, xd = (slice(0, cols - dx), slice(dx, cols)) if dx >= 0 else (slice(-dx, cols), slice(0, cols + dx))
    out[:, yd, xd] = bands[:, ys, xs]
    return out


def scene_metadata(runs: list[dict], cache: Path) -> dict:
    known = json.loads(cache.read_text()) if cache.is_file() else {}
    wanted = {}
    for run in runs:
        for scene in run["scenes"]:
            href = scene.get("assets", {}).get("B04_10m", {}).get("asset", "")
            match = ITEM.search(href)
            if match and scene["scene_id"] not in known:
                wanted.setdefault(match.group(1), {})[match.group(2)] = scene["scene_id"]
    for collection, items in wanted.items():
        ids = list(items)
        for start in range(0, len(ids), 100):
            chunk = ids[start:start + 100]
            response = requests.post(SEARCH, json={"collections": [collection], "ids": chunk, "limit": 100}, timeout=60)
            response.raise_for_status()
            for feature in response.json()["features"]:
                p = feature["properties"]
                known[items[feature["id"]]] = {
                    "item_id": feature["id"], "collection": collection, "datetime": p.get("datetime"),
                    "sun_elevation": p.get("view:sun_elevation"), "sun_azimuth": p.get("view:sun_azimuth"),
                    "solar_zenith_mean": p.get("s2:mean_solar_zenith"),
                    "solar_azimuth_mean": p.get("s2:mean_solar_azimuth"),
                    "view_incidence_angle": p.get("view:incidence_angle"),
                    "view_azimuth": p.get("view:azimuth"),
                    "processing_baseline": p.get("s2:processing_baseline"),
                    "aot_retrieval_method": p.get("s2:aot_retrieval_method"),
                    "water_vapour_retrieval_method": p.get("s2:water_vapour_retrieval_method"),
                    "boa_add_offset_applied": p.get("earthsearch:boa_offset_applied"),
                    "cloud_cover": p.get("eo:cloud_cover")}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n")
    return known


def analyse_quarter(run: dict, buffers: gpd.GeoSeries, lines: gpd.GeoSeries, rules: dict, scene_rows: list,
                    store: dict) -> list[dict]:
    windows = ROOT / run["scene_windows"]
    scenes = sorted((s for s in run["scenes"] if s.get("status") == "validated"), key=lambda s: s["acquisition_utc"])
    handles = {s["scene_id"]: np.load(windows / f"{s['scene_id']}.npz", allow_pickle=False) for s in scenes}
    scale = {s["scene_id"]: (s["assets"]["B04_10m"]["boa_offset"], s["assets"]["B04_10m"]["boa_quantification"])
             for s in scenes}
    scene_bright = {s["scene_id"]: [] for s in scenes}
    rows = []
    try:
        for segment in sorted(buffers.index[buffers.index.str.startswith(run["corridor_id"])]):
            grid = segment_grid(buffers[segment])
            inside = grid["inside"]
            road = geometry_mask([lines[segment].buffer(10)], out_shape=grid["shape"], transform=grid["transform"],
                                 invert=True) & inside if segment in lines.index else np.zeros_like(inside)
            stacks, masks, used = [], [], []
            for s in scenes:
                data = handles[s["scene_id"]]
                key = f"{segment}__dn"
                if key not in data.files:
                    continue
                dn, scl = data[key], data[f"{segment}__scl"]
                offset, quant = scale[s["scene_id"]]
                refl = (dn.astype("float32") + offset) / quant
                mask = inside & np.isin(scl, list(DEFAULT_VALID_SCL)) & (dn != 0).all(axis=0)
                if mask.any():
                    scene_bright[s["scene_id"]].append(float(np.median(refl.mean(axis=0)[mask])))
                stacks.append(refl)
                masks.append(mask)
                used.append(s)
            if not stacks:
                continue
            full = composite(stacks, masks)
            valid = np.any(masks, axis=0) & inside
            brightness = full.mean(axis=0)
            with np.errstate(all="ignore"):
                ndvi = (full[1] - full[0]) / (full[1] + full[0])
            store[(segment, run["quarter"])] = (brightness.astype("float32"), ndvi.astype("float32"), valid)
            row = {"corridor_id": run["corridor_id"], "segment_id": segment, "quarter": run["quarter"],
                   "scenes": len(stacks), "valid_fraction": float(valid.sum() / inside.sum()),
                   "valid_obs_median": float(np.median(np.sum(masks, axis=0)[inside])),
                   "orbits": ";".join(sorted({re.search(r"_R(\d{3})_", s["scene_id"]).group(1) for s in used})),
                   "baselines": ";".join(sorted({re.search(r"_N(\d{4})_", s["scene_id"]).group(1) for s in used})),
                   "other_processing_scenes": sum(bool(s.get("processing_match") == "other_processing") for s in used),
                   "brightness_median": float(np.nanmedian(brightness[valid])),
                   "brightness_road_median": float(np.nanmedian(brightness[valid & road])) if (valid & road).any() else None,
                   "brightness_offroad_median": float(np.nanmedian(brightness[valid & ~road])),
                   "pixels": int(valid.sum())}
            for name, rule in rules.items():
                row[f"{name}_pct"] = sand_pct(full, valid, rule)
                if len(stacks) >= 4:
                    halves = {"alt": (slice(0, None, 2), slice(1, None, 2)),
                              "early_late": (slice(0, len(stacks) // 2), slice(len(stacks) // 2, None))}
                    for split, (a, b) in halves.items():
                        va, vb = np.any(masks[a], axis=0) & inside, np.any(masks[b], axis=0) & inside
                        pa = sand_pct(composite(stacks[a], masks[a]), va, rule)
                        pb = sand_pct(composite(stacks[b], masks[b]), vb, rule)
                        row[f"{name}_{split}_diff_pp"] = None if pa is None or pb is None else abs(pa - pb)
                        if split == "early_late" and pa is not None and pb is not None:
                            row[f"{name}_late_minus_early_pp"] = pb - pa
            for t in THRESHOLDS:
                row[f"bg_pct_T{t:.3f}"] = sand_pct(full, valid, rules["brightness_gap"] | {"brightness_min": t})
            shifts = []
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                moved = shifted(full, dy, dx)
                ok = valid & np.isfinite(moved).all(axis=0)
                p = sand_pct(moved, ok, rules["brightness_gap"])
                q = sand_pct(full, ok, rules["brightness_gap"])
                if p is not None and q is not None:
                    shifts.append(abs(p - q))
            row["bg_one_pixel_shift_max_pp"] = max(shifts) if shifts else None
            rows.append(row)
    finally:
        for handle in handles.values():
            handle.close()
    for s in scenes:
        values = scene_bright[s["scene_id"]]
        scene_rows.append({"corridor_id": run["corridor_id"], "quarter": run["quarter"], "scene_id": s["scene_id"],
                           "acquisition_utc": s["acquisition_utc"], "segments": len(values),
                           "brightness_median_of_segment_medians": float(np.median(values)) if values else None})
    return rows


def summarise(frame: pd.DataFrame, scenes: pd.DataFrame) -> dict:
    out = {}
    for name in ("brightness_gap", "existing_rule"):
        col = f"{name}_pct"
        lookup = frame.set_index(["segment_id", "quarter"])
        changes = []
        for r in frame.itertuples():
            nxt = (r.segment_id, next_quarter(r.quarter))
            if nxt in lookup.index:
                b = lookup.loc[nxt]
                changes.append({"segment_id": r.segment_id, "from": r.quarter, "to": nxt[1],
                                "change_pp": b[col] - getattr(r, col),
                                "noise_from": getattr(r, f"{name}_alt_diff_pp", np.nan),
                                "noise_to": b.get(f"{name}_alt_diff_pp", np.nan)})
        ch = pd.DataFrame(changes)
        noise = frame[f"{name}_alt_diff_pp"].dropna()
        p90 = float(noise.quantile(0.9)) if len(noise) else None
        absch = ch.change_pp.abs() if len(ch) else pd.Series(dtype=float)
        seg_noise = ch[["noise_from", "noise_to"]].max(axis=1) if len(ch) else pd.Series(dtype=float)
        means = frame.groupby("segment_id")[col].mean()
        within = frame.groupby("segment_id")[col].std(ddof=1)
        quarters = sorted(frame.quarter.unique())
        by_q = frame.groupby("quarter")[col]
        entry = {
            "segment_quarters": len(frame), "transitions": len(ch),
            "half_split_alternating_pp": {"median": float(noise.median()), "p90": p90} if len(noise) else None,
            "half_split_early_late_pp": {"median": float(frame[f"{name}_early_late_diff_pp"].median()),
                                         "p90": float(frame[f"{name}_early_late_diff_pp"].quantile(0.9))},
            "late_minus_early_within_quarter_pp_median": float(frame[f"{name}_late_minus_early_pp"].median()),
            "abs_change_pp": {"median": float(absch.median()), "p90": float(absch.quantile(0.9))} if len(ch) else None,
            "share_changes_exceeding": {
                "A_pooled_p90_half_split (as reported: 31%)": float((absch > p90).mean()) if len(ch) else None,
                "B_pooled_p90_half_split_over_sqrt2 (full-composite noise)": float((absch > p90 / np.sqrt(2)).mean()) if len(ch) else None,
                "C_larger_own_half_split_of_both_quarters": float((absch > seg_noise).mean()) if len(ch) else None,
            },
            "criteria_definitions": {
                "A": "|change| > pooled 90th percentile of |half A - half B| over all segment-quarters (alternating split)",
                "B": "as A divided by sqrt(2): two half composites differ by about sqrt(2) times more than two full ones",
                "C": "|change| > the larger alternating half-split difference of the two quarters, segment by segment",
            },
            "variance_decomposition_pp": {
                "between_segment_sd_of_means": float(means.std(ddof=1)),
                "within_segment_sd_over_quarters_median": float(within.median()),
                "share_of_variance_between_segments": float(means.var(ddof=1) / frame[col].var(ddof=1)),
            },
            "quarter_means_pct": {q: float(by_q.mean()[q]) for q in quarters},
            "quarter_medians_pct": {q: float(by_q.median()[q]) for q in quarters},
        }
        if name == "brightness_gap":
            cols = [f"bg_pct_T{t:.3f}" for t in THRESHOLDS]
            lo, hi = cols[2], cols[4]
            entry["threshold_sensitivity"] = {
                "mean_pct_by_threshold": {f"{t:.3f}": float(frame[c].mean()) for t, c in zip(THRESHOLDS, cols)},
                "pp_per_0.01_brightness_at_frozen_threshold_mean": float(((frame[lo] - frame[hi]) / 2).mean()),
                "pp_per_0.01_brightness_median": float(((frame[lo] - frame[hi]) / 2).median()),
            }
            entry["one_pixel_registration_shift_pp"] = {"median": float(frame.bg_one_pixel_shift_max_pp.median()),
                                                        "p90": float(frame.bg_one_pixel_shift_max_pp.quantile(0.9))}
        out[name] = entry
    # illumination: is the quarter-to-quarter brightness change uniform across surfaces?
    q = sorted(frame.quarter.unique())
    bright = {}
    for metric in ("brightness_median", "brightness_road_median", "brightness_offroad_median"):
        bright[metric] = {k: float(v) for k, v in frame.groupby("quarter")[metric].median().items()}
    ratios = {}
    piv = {m: frame.pivot(index="segment_id", columns="quarter", values=m) for m in
           ("brightness_road_median", "brightness_offroad_median")}
    for a, b in zip(q, q[1:]):
        ratios[f"{b}/{a}"] = {m.replace("brightness_", "").replace("_median", ""):
                              {"median": float((piv[m][b] / piv[m][a]).median()),
                               "iqr": [float((piv[m][b] / piv[m][a]).quantile(0.25)),
                                       float((piv[m][b] / piv[m][a]).quantile(0.75))]}
                              for m in piv}
    out["illumination"] = {"segment_median_brightness_by_quarter": bright, "brightness_ratio_by_surface": ratios}
    if len(scenes) and "solar_zenith" in scenes:
        s = scenes.dropna(subset=["solar_zenith", "brightness_median_of_segment_medians"])
        out["illumination"]["scene_level"] = {
            "scenes": len(s),
            "spearman_brightness_vs_solar_zenith": float(s.brightness_median_of_segment_medians.corr(s.solar_zenith, method="spearman")),
            "solar_zenith_by_quarter_mean": {k: float(v) for k, v in s.groupby("quarter").solar_zenith.mean().items()},
            "view_incidence_by_quarter_mean": {k: float(v) for k, v in s.groupby("quarter").view_incidence_angle.mean().items()},
            "spearman_brightness_vs_view_incidence": float(s.brightness_median_of_segment_medians.corr(s.view_incidence_angle, method="spearman")),
            "scene_brightness_by_quarter_median": {k: float(v) for k, v in s.groupby("quarter").brightness_median_of_segment_medians.median().items()},
            "baselines": s.processing_baseline.value_counts().to_dict() if "processing_baseline" in s else {},
        }
    return out


def pixel_level(store: dict, quarters: list[str], rule: dict) -> dict:
    """Quarter-to-quarter brightness ratios by surface brightness, on the common valid footprint.

    Pixels are stratified by their mean brightness over the two quarters. A
    shift caused by illumination, Sun-view geometry or atmospheric correction
    acts on every surface similarly; a change in sand cover alters mainly the
    pixels that change surface. The counterfactual applies each segment's
    median brightness ratio to the earlier quarter and recomputes sand percent:
    the share of the observed change that a uniform segment-wide brightness
    scaling reproduces. A uniform scaling can come from illumination or from a
    real segment-wide surface change (moisture, dust), so this bounds rather
    than identifies the cause.
    """
    t, ndvi_max = rule["brightness_min"], rule["ndvi_max"]
    out = {}
    for a, b in zip(quarters, quarters[1:]):
        strata = {"dark_<0.45": [], "mid_0.45-0.55": [], "bright_>=0.55": []}
        observed, uniform, common_vs_full = [], [], []
        for (segment, q), (ba, na, va) in store.items():
            if q != a or (segment, b) not in store:
                continue
            bb, nb, vb = store[(segment, b)]
            common = va & vb & np.isfinite(ba) & np.isfinite(bb)
            if common.sum() < 50:
                continue
            mean = (ba + bb) / 2
            ratio = bb / ba
            for name, sel in (("dark_<0.45", mean < 0.45), ("mid_0.45-0.55", (mean >= 0.45) & (mean < 0.55)),
                              ("bright_>=0.55", mean >= 0.55)):
                m = common & sel
                if m.sum() >= 20:
                    strata[name].append(float(np.median(ratio[m])))
            r = float(np.median(ratio[common]))
            sand = lambda br, nd: 100.0 * ((br >= t) & (nd <= ndvi_max))[common].mean()
            pa, pb = sand(ba, na), sand(bb, nb)
            observed.append(pb - pa)
            uniform.append(sand(ba * r, na) - pa)
            full_a = 100.0 * ((ba >= t) & (na <= ndvi_max))[va].mean()
            full_b = 100.0 * ((bb >= t) & (nb <= ndvi_max))[vb].mean()
            common_vs_full.append(abs((full_b - full_a) - (pb - pa)))
        obs, uni = np.array(observed), np.array(uniform)
        out[f"{a}->{b}"] = {
            "segments": len(obs),
            "median_ratio_by_brightness_stratum": {k: (float(np.median(v)) if v else None) for k, v in strata.items()},
            "segments_per_stratum": {k: len(v) for k, v in strata.items()},
            "mean_observed_change_pp": float(obs.mean()) if len(obs) else None,
            "mean_change_from_uniform_scaling_pp": float(uni.mean()) if len(uni) else None,
            "corr_observed_vs_uniform_scaling": float(np.corrcoef(obs, uni)[0, 1]) if len(obs) > 2 else None,
            "median_abs_residual_after_uniform_scaling_pp": float(np.median(np.abs(obs - uni))) if len(obs) else None,
            "common_vs_full_footprint_change_diff_pp_max": float(max(common_vs_full)) if common_vs_full else None,
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corridor", default="ahsa_salwa")
    ap.add_argument("--quarters", nargs="*")
    ap.add_argument("--name", default=None)
    ap.add_argument("--no-stac", action="store_true", help="skip fetching Sun/view geometry")
    a = ap.parse_args()
    runs = sorted((ROOT / "outputs/satellite/cog_archive_review/_runs" / a.corridor).glob("*.json"))
    runs = [json.loads(p.read_text()) for p in runs if not a.quarters or p.stem in a.quarters]
    runs = [r for r in runs if (ROOT / r["scene_windows"]).is_dir()]
    if not runs:
        raise SystemExit("no corridor-quarter with saved scene windows")
    out = OUT / (a.name or f"{a.corridor}_{runs[0]['quarter']}_{runs[-1]['quarter']}")
    out.mkdir(parents=True, exist_ok=True)
    buffers = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id").geometry
    lines = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="segments_1km").set_index("segment_id").geometry
    rules = rule_settings()
    rows, scene_rows, store = [], [], {}
    for run in runs:
        rows += analyse_quarter(run, buffers, lines, rules, scene_rows, store)
        print(run["quarter"], len(rows), flush=True)
    frame = pd.DataFrame(rows)
    scenes = pd.DataFrame(scene_rows)
    if not a.no_stac:
        meta = scene_metadata(runs, OUT / "scene_metadata_cache.json")
        scenes = scenes.join(pd.DataFrame.from_dict(meta, orient="index"), on="scene_id")
        scenes["solar_zenith"] = 90.0 - scenes.sun_elevation
    frame.to_csv(out / "segment_quarter.csv", index=False)
    scenes.to_csv(out / "scene_brightness.csv", index=False)
    summary = {"corridor": a.corridor, "quarters": [r["quarter"] for r in runs],
               "rules": rules, "status": "diagnostic only; no rule change and no target approval",
               **summarise(frame, scenes),
               "pixel_level": pixel_level(store, sorted(frame.quarter.unique()), rules["brightness_gap"])}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=float) + "\n")
    print(json.dumps(summary["brightness_gap"]["share_changes_exceeding"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
