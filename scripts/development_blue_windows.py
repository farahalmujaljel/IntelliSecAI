"""Targeted read of the blue band (B02) for a fixed development subset.

    .venv/bin/python scripts/development_blue_windows.py [--workers 8]

The archive keeps B04, B08, B11 and SCL. A scale-invariant red-blue index
separates the development sand and non-sand points, so testing it over time
needs B02 on the same 10 m grids. This reads B02 only, from the same public
L2A products already validated in the Salwa 2021 run records, for a fixed
systematic subset of Salwa segments. It is not an archive run: no new scenes,
no composites, nothing published; SCL masks are reused from the existing
windows.

Subset: every fifth Salwa segment from s0003, excluding the six independent
evaluation sites and every segment that already has a reference packet or
development points (s0010 s0020 s0030 s0039 s0050 s0120 s0129 s0143). 2025 is
never read.
"""
from __future__ import annotations

import argparse
import os
import time
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mheel.cog_archive import GDAL_ENV, segment_grid  # noqa: E402

RUNS = ROOT / "outputs/satellite/cog_archive_review/_runs/ahsa_salwa"
OUT = ROOT / "data/interim/development_blue/ahsa_salwa"
QUARTERS = ("2021Q1", "2021Q2", "2021Q3", "2021Q4")
EXCLUDED = {f"ahsa_salwa-s{n:04d}" for n in (10, 20, 30, 39, 50, 120, 129, 143)}


def development_segments(index) -> list[str]:
    ordered = sorted(s for s in index if s.startswith("ahsa_salwa-"))
    return [s for s in ordered[2::5] if s not in EXCLUDED]


def read_one(scene: dict, segments: list[str], grids: dict, out: Path) -> str:
    target = out / f"{scene['scene_id']}.npz"
    if target.exists():
        return "kept"
    error = ""
    for attempt in range(4):
        try:
            return _read(scene, segments, grids, target)
        except Exception as exc:  # truncated or stalled remote reads are retried, then recorded
            error = f"{type(exc).__name__}: {exc}"
            time.sleep(5 * (attempt + 1))
    return "failed " + error[:300]


def _read(scene: dict, segments: list[str], grids: dict, target: Path) -> str:
    href = scene["assets"]["B04_10m"]["asset"].replace("/B04.tif", "/B02.tif")
    arrays = {}
    with rasterio.Env(**GDAL_ENV), rasterio.open(href) as src:
        for segment in segments:
            g = grids[segment]
            with WarpedVRT(src, crs="EPSG:32639", transform=g["transform"], width=g["shape"][1], height=g["shape"][0],
                           src_nodata=0, nodata=0, resampling=Resampling.nearest) as vrt:
                arrays[f"{segment}__b02"] = vrt.read(1)
    tmp = target.with_name(f"{target.stem}.{os.getpid()}.tmp.npz")
    np.savez_compressed(tmp, **arrays)
    tmp.rename(target)
    return "read"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--quarters", nargs="+", default=list(QUARTERS))
    a = ap.parse_args()
    buffers = gpd.read_file(ROOT / "data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id").geometry
    segments = development_segments(buffers.index)
    grids = {s: segment_grid(buffers[s]) for s in segments}
    manifest = {"segments": segments, "quarters": {}}
    for quarter in a.quarters:
        run = json.loads((RUNS / f"{quarter}.json").read_text())
        scenes = [s for s in run["scenes"] if s.get("status") == "validated"]
        out = OUT / quarter
        out.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(a.workers) as pool:
            results = list(pool.map(lambda s: read_one(s, segments, grids, out), scenes))
        failed = {s["scene_id"]: r for s, r in zip(scenes, results) if r.startswith("failed")}
        manifest["quarters"][quarter] = {"scenes": len(scenes), "read": results.count("read"),
                                         "kept": results.count("kept"), "failed": failed}
        print(quarter, manifest["quarters"][quarter], flush=True)
    if list(a.quarters) == list(QUARTERS):
        (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
