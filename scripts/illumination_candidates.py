"""Freeze illumination-robust sand candidates on development data, then test their temporal behaviour.

    .venv/bin/python scripts/illumination_candidates.py

Step 1 (freeze). From the 18 development points only (Salwa s0050, Batha
s0154) derive each candidate's threshold with the pooled class-gap midpoint
and write candidates_v0.json with its SHA-256 before any temporal number is
computed. The six independent evaluation sites are not read.

Step 2 (development diagnostics). On the fixed 30-segment Salwa development
subset (scripts/development_blue_windows.py) and every validated 2021 scene,
compare candidates with the frozen brightness-gap and original rules:
seasonal pattern, single-scene sand fraction against solar zenith, half-split
repeatability, change-versus-noise shares (criteria A/B/C as in
temporal_reliability.py), between-segment spread, and spatial agreement with
the frozen brightness-gap map. These are diagnostics for choosing what to
evaluate next, not accuracy. A candidate that merely flattens the seasonal
curve is not better: it also has to keep the between-segment pattern and the
development separation.

Candidates (all keep the frozen NDVI <= 0.2 and SWIR1 >= 0.08 terms):
  brightness_gap        frozen comparator, brightness >= 0.505116656422615
  existing_rule         frozen comparator, brightness >= 0.12
  bg_cfactor            brightness of Roy et al. (2016) c-factor normalised
                        reflectance (nadir view, solar zenith 30 deg) >= its
                        own development gap midpoint
  bg_road_normalised    brightness divided by the scene's road-pixel factor
                        (median road-centreline brightness over the subset in
                        that scene / its 2021 median) >= 0.5051; diagnostic
                        only, because the Batha development scene has no
                        road factor and the threshold cannot be re-derived
  red_blue_index        (red - blue) / (red + blue) >= its development gap
                        midpoint; unchanged by any uniform brightness scale
"""
from __future__ import annotations

import hashlib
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
from mheel.illumination import REFERENCE_SOLAR_ZENITH, c_factor, gap_threshold, normalised_difference  # noqa: E402
from mheel.imagery import DEFAULT_VALID_SCL  # noqa: E402

DEV = ROOT / "outputs/review/reference_validation/mapper_diagnostics/development_point_features_matched.csv"
FROZEN = ROOT / "outputs/review/reference_validation/mapper_diagnostics/frozen_mappers.json"
RUNS = ROOT / "outputs/satellite/cog_archive_review/_runs/ahsa_salwa"
WINDOWS = ROOT / "data/interim/cog_archive/ahsa_salwa"
BLUE = ROOT / "data/interim/development_blue/ahsa_salwa"
META = ROOT / "outputs/review/target_validation_provisional/temporal_reliability/scene_metadata_cache.json"
OUT = ROOT / "outputs/review/illumination_candidates"
SEARCH = "https://earth-search.aws.element84.com/v1/search"
QUARTERS = ("2021Q1", "2021Q2", "2021Q3", "2021Q4")
BANDS = ("red", "nir", "swir16", "blue")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stac_geometry(item_ids: list[str]) -> dict:
    """Sun and view angles. Items of the older sentinel-2-l2a collection carry no view
    angles; for them the view is taken as nadir and flagged (Sentinel-2 view zenith is
    at most about 12 degrees, so the c-factor then corrects the sun angle only)."""
    out = {}
    for collection in ("sentinel-2-c1-l2a", "sentinel-2-l2a"):
        wanted = [i for i in item_ids if i not in out]
        if not wanted:
            break
        response = requests.post(SEARCH, json={"collections": [collection], "ids": wanted, "limit": 50}, timeout=60)
        response.raise_for_status()
        for f in response.json()["features"]:
            p = f["properties"]
            assumed = "view:incidence_angle" not in p or "view:azimuth" not in p
            out[f["id"]] = {"sza": 90 - p["view:sun_elevation"], "saa": p["view:sun_azimuth"],
                            "vza": 0.0 if assumed else p["view:incidence_angle"],
                            "vaa": 0.0 if assumed else p["view:azimuth"], "view_assumed_nadir": assumed}
    missing = set(item_ids) - set(out)
    if missing:
        raise SystemExit(f"no STAC geometry for {sorted(missing)}")
    return out


def scene_geometry(meta: dict, scene_ids: set[str]) -> dict:
    """Sun and view angles per scene id from the public catalogue, cached beside the outputs."""
    cache = OUT / "scene_geometry.json"
    known = json.loads(cache.read_text()) if cache.exists() else {}
    items = {}
    for quarter in QUARTERS:
        for sc in json.loads((RUNS / f"{quarter}.json").read_text())["scenes"]:
            m = re.search(r"/([^/]+_L2A)/B04\.tif$", sc.get("assets", {}).get("B04_10m", {}).get("asset", ""))
            if m:
                items[sc["scene_id"]] = m.group(1)
    want = {items[s]: s for s in scene_ids if s not in known}
    ids = sorted(want)
    for start in range(0, len(ids), 50):
        for item, g in stac_geometry(ids[start:start + 50]).items():
            known[want[item]] = g
    cache.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n")
    return known


def factors(g: dict) -> np.ndarray:
    raa = g["saa"] - g["vaa"]
    return np.array([c_factor(b, g["sza"], g["vza"], raa) for b in BANDS])


def freeze() -> dict:
    dev = pd.read_csv(DEV)
    frozen = json.loads(FROZEN.read_text())["mappers"]["brightness_gap"]
    geo = stac_geometry(sorted(dev.public_item.unique()))
    cf = np.vstack([factors(geo[i]) for i in dev.public_item])
    refl = dev[list(BANDS)].to_numpy()
    corrected = refl * cf
    feats = {"bg_cfactor": corrected[:, :3].mean(axis=1),
             "red_blue_index": normalised_difference(dev.red, dev.blue)}
    sand = (dev.reference_label == "sand").to_numpy()
    spec = {"version": "v0", "status": "development candidates; not evaluated on independent labels",
            "development_input": {"path": str(DEV.relative_to(ROOT)), "sha256": sha(DEV), "points": int(len(dev)),
                                  "sand": int(sand.sum()), "non_sand": int((~sand).sum())},
            "frozen_comparator_sha256": sha(FROZEN),
            "shared_terms": {"ndvi_max": frozen["ndvi_max"], "swir_min": frozen["swir_min"]},
            "reference_solar_zenith_deg": REFERENCE_SOLAR_ZENITH,
            "brdf_coefficients": "Roy et al. 2016 RSE 176 Table 1 (fixed, global)",
            "development_scene_geometry": geo, "candidates": {}}
    for name, values in feats.items():
        spec["candidates"][name] = gap_threshold(values[sand], values[~sand])
    spec["candidates"]["bg_road_normalised"] = {"separable": None, "direction": "sand_above",
                                                "threshold": frozen["brightness_min"],
                                                "note": "threshold carried from the frozen candidate; road factor "
                                                        "not computable for the Batha development scene"}
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "candidates_v0.json"
    path.write_text(json.dumps(spec, indent=2) + "\n")
    spec["_sha256"] = sha(path)
    return spec


def classify(name: str, b: np.ndarray, valid: np.ndarray, spec: dict, frozen: dict) -> np.ndarray:
    red, nir, swir, blue = b
    with np.errstate(all="ignore"):
        ndvi = (nir - red) / (nir + red)
        base = valid & (ndvi <= spec["shared_terms"]["ndvi_max"]) & (swir >= spec["shared_terms"]["swir_min"])
        bright = (red + nir + swir) / 3
        if name in ("brightness_gap", "existing_rule"):
            return base & (bright >= frozen[name]["brightness_min"])
        if name in ("bg_cfactor", "bg_road_normalised"):
            return base & (bright >= spec["candidates"][name]["threshold"])
        if name == "red_blue_index":
            return base & ((red - blue) / (red + blue) >= spec["candidates"][name]["threshold"])
    raise KeyError(name)


CANDIDATES = ("brightness_gap", "existing_rule", "bg_cfactor", "bg_road_normalised", "red_blue_index")


def load(segments: list[str], buffers, lines, meta: dict):
    """Per quarter: scenes (sorted) and per segment the reflectance stack and masks."""
    data = {}
    for quarter in QUARTERS:
        run = json.loads((RUNS / f"{quarter}.json").read_text())
        scenes = sorted((s for s in run["scenes"] if s.get("status") == "validated"), key=lambda s: s["acquisition_utc"])
        per_seg = {seg: [] for seg in segments}
        for s in scenes:
            sid = s["scene_id"]
            blue_file = BLUE / quarter / f"{sid}.npz"
            if not blue_file.exists():
                continue
            a = s["assets"]["B04_10m"]
            with np.load(WINDOWS / quarter / f"{sid}.npz") as w, np.load(blue_file) as bl:
                for seg in segments:
                    if f"{seg}__dn" not in w.files:
                        continue
                    dn, scl, b02 = w[f"{seg}__dn"], w[f"{seg}__scl"], bl[f"{seg}__b02"]
                    stack = np.concatenate([dn, b02[None]]).astype("float32")
                    refl = (stack + a["boa_offset"]) / a["boa_quantification"]
                    mask = np.isin(scl, list(DEFAULT_VALID_SCL)) & (stack != 0).all(axis=0)
                    per_seg[seg].append((sid, refl, mask))
        data[quarter] = {"scenes": scenes, "segments": per_seg}
    return data


def load_frozen() -> dict:
    """Use the existing freeze if there is one; never refreeze after diagnostics have been seen."""
    path = OUT / "candidates_v0.json"
    if path.exists():
        spec = json.loads(path.read_text())
        spec["_sha256"] = sha(path)
        if spec["development_input"]["sha256"] != sha(DEV):
            raise SystemExit("development input changed since the freeze")
        return spec
    return freeze()


def main() -> int:
    spec = load_frozen()
    print("frozen", json.dumps({k: v.get("threshold") for k, v in spec["candidates"].items()}), spec["_sha256"])
    frozen = json.loads(FROZEN.read_text())["mappers"]
    buffers = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id").geometry
    lines = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="segments_1km").set_index("segment_id").geometry
    segments = json.loads((BLUE / "manifest.json").read_text())["segments"]
    meta = json.loads(META.read_text())
    grids = {s: segment_grid(buffers[s]) for s in segments}
    roads = {s: geometry_mask([lines[s].buffer(10)], out_shape=grids[s]["shape"], transform=grids[s]["transform"],
                              invert=True) & grids[s]["inside"] for s in segments}
    data = load(segments, buffers, lines, meta)

    # per-scene geometry factors and the road factor
    angles = scene_geometry(meta, {sid for q in QUARTERS for items in data[q]["segments"].values() for sid, _, _ in items})
    geo = {}
    road_bright = {}
    for quarter in QUARTERS:
        for seg, items in data[quarter]["segments"].items():
            for sid, refl, mask in items:
                if sid not in geo:
                    geo[sid] = {**angles[sid], "quarter": quarter}
                    geo[sid]["cf"] = factors(geo[sid])
                m = mask & roads[seg]
                if m.any():
                    road_bright.setdefault(sid, []).append(float(np.median(refl[:3, m].mean(axis=0))))
    road_scene = {sid: float(np.median(v)) for sid, v in road_bright.items()}
    road_ref = float(np.median(list(road_scene.values())))
    road_factor = {sid: v / road_ref for sid, v in road_scene.items()}

    def transform(name: str, sid: str, refl: np.ndarray) -> np.ndarray:
        if name == "bg_cfactor":
            return refl * geo[sid]["cf"][:, None, None]
        if name == "bg_road_normalised":
            return refl / road_factor.get(sid, 1.0)
        return refl

    def pct(name, items, inside):
        if not items:
            return None
        stack = np.stack([np.where(m, transform(name, sid, r), np.nan) for sid, r, m in items])
        with np.errstate(all="ignore"):
            comp = np.nanmedian(stack, axis=0)
        valid = inside & np.any([m for _, _, m in items], axis=0)
        if not valid.any():
            return None
        return 100.0 * classify(name, comp, valid, spec, frozen).sum() / valid.sum()

    rows, scene_rows = [], []
    for quarter in QUARTERS:
        for seg, items in data[quarter]["segments"].items():
            inside = grids[seg]["inside"]
            row = {"segment_id": seg, "quarter": quarter, "scenes": len(items)}
            for name in CANDIDATES:
                row[f"{name}_pct"] = pct(name, items, inside)
                if len(items) >= 4:
                    a, b = pct(name, items[0::2], inside), pct(name, items[1::2], inside)
                    row[f"{name}_alt_diff_pp"] = None if a is None or b is None else abs(a - b)
            rows.append(row)
        # single-scene sand fraction pooled over the subset
        by_scene = {}
        for seg, items in data[quarter]["segments"].items():
            inside = grids[seg]["inside"]
            for sid, refl, mask in items:
                v = inside & mask
                rec = by_scene.setdefault(sid, {"pixels": 0, **{n: 0 for n in CANDIDATES}})
                rec["pixels"] += int(v.sum())
                for name in CANDIDATES:
                    rec[name] += int(classify(name, transform(name, sid, refl), v, spec, frozen).sum())
        for sid, rec in by_scene.items():
            if rec["pixels"] < 1000:
                continue
            scene_rows.append({"scene_id": sid, "quarter": quarter, "solar_zenith": geo[sid]["sza"],
                               "view_zenith": geo[sid]["vza"], "road_factor": road_factor.get(sid),
                               "pixels": rec["pixels"],
                               **{f"{n}_scene_pct": 100.0 * rec[n] / rec["pixels"] for n in CANDIDATES}})
    frame, scenes = pd.DataFrame(rows), pd.DataFrame(scene_rows)
    frame.to_csv(OUT / "segment_quarter.csv", index=False)
    scenes.to_csv(OUT / "scene_level.csv", index=False)

    summary = {"candidates_sha256": spec["_sha256"], "segments": len(segments), "scenes": int(len(scenes)),
               "road_factor": {"spearman_with_solar_zenith": float(scenes.road_factor.corr(scenes.solar_zenith, method="spearman")),
                               "by_quarter_median": scenes.groupby("quarter").road_factor.median().round(4).to_dict()},
               "c_factor_mean_brightness_bands_by_quarter": {
                   q: float(np.mean([geo[s]["cf"][:3].mean() for s in geo if geo[s]["quarter"] == q])) for q in QUARTERS},
               "thresholds": {k: v.get("threshold") for k, v in spec["candidates"].items()},
               "candidates": {}}
    ref = frame.groupby("segment_id").brightness_gap_pct.mean()
    order = {q: i for i, q in enumerate(QUARTERS)}
    for name in CANDIDATES:
        col = f"{name}_pct"
        piv = frame.pivot(index="segment_id", columns="quarter", values=col)
        changes = []
        noise = frame.set_index(["segment_id", "quarter"])[f"{name}_alt_diff_pp"]
        for a, b in zip(QUARTERS[:-1], QUARTERS[1:]):
            for seg in piv.index:
                if pd.notna(piv.at[seg, a]) and pd.notna(piv.at[seg, b]):
                    changes.append((abs(piv.at[seg, b] - piv.at[seg, a]), max(noise.get((seg, a), np.nan), noise.get((seg, b), np.nan))))
        ch = pd.DataFrame(changes, columns=["abs", "own"])
        p90 = float(noise.dropna().quantile(0.9))
        qmean = frame.groupby("quarter")[col].mean()
        summary["candidates"][name] = {
            "quarter_mean_pct": qmean.round(2).to_dict(),
            "seasonal_amplitude_pp": float(qmean.max() - qmean.min()),
            "q4_minus_q3_pp": float(qmean["2021Q4"] - qmean["2021Q3"]),
            "segment_quarters_at_0_or_100": int(((frame[col] <= 0) | (frame[col] >= 100)).sum()),
            "between_segment_sd_pp": float(piv.mean(axis=1).std()),
            "within_segment_sd_median_pp": float(piv.std(axis=1).median()),
            "half_split_p90_pp": p90,
            "abs_change_median_pp": float(ch["abs"].median()),
            "share_changes_exceeding": {"A_pooled_p90": float((ch["abs"] > p90).mean()),
                                        "B_pooled_p90_over_sqrt2": float((ch["abs"] > p90 / np.sqrt(2)).mean()),
                                        "C_own_half_split": float((ch["abs"] > ch["own"]).mean())},
            "scene_pct_spearman_with_solar_zenith": float(scenes[f"{name}_scene_pct"].corr(scenes.solar_zenith, method="spearman")),
            "segment_mean_spearman_with_frozen_brightness_gap": float(piv.mean(axis=1).corr(ref, method="spearman")),
        }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
