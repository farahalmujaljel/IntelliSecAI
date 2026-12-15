"""Quarterly composites from public Sentinel-2 L2A Cloud-Optimized GeoTIFFs.

This backend reproduces the bounded CDSE archive composites (same segment grid,
SCL policy, reflectance scaling and per-pixel median) but reads only the
buffer windows of each catalogued product from the Earth Search mirror of the
ESA L2A archive, instead of downloading whole native products.

Every CDSE catalogue scene is matched to exactly one public item by platform,
sensing date and MGRS tile, with the acquisition time checked. A scene without
a counterpart is recorded as failed, so its quarter stays partial. Per-scene
ledgers record the public item, collection, processing baselines of both
copies, asset URLs and the STAC file checksums where the mirror publishes them.
"""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import json
from pathlib import Path
import re
import time
from tempfile import NamedTemporaryFile
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling
import requests

from .imagery import DEFAULT_VALID_SCL, quarterly_median
from .io import sha256, write_csv, write_json

EARTH_SEARCH = "https://earth-search.aws.element84.com/v1/search"
COLLECTIONS = ["sentinel-2-c1-l2a", "sentinel-2-l2a"]
# Public asset key, repo band name, native resolution (m).
ASSETS = [("red", "B04_10m", 10), ("nir", "B08_10m", 10), ("swir16", "B11_20m", 20), ("scl", "SCL_20m", 20)]
GDAL_ENV = {
    "AWS_NO_SIGN_REQUEST": "YES", "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif", "GDAL_HTTP_TIMEOUT": 60, "GDAL_HTTP_CONNECTTIMEOUT": 20,
    "GDAL_HTTP_MAX_RETRY": 6, "GDAL_HTTP_RETRY_DELAY": 2, "GDAL_CACHEMAX": 1024, "VSI_CACHE": True,
    # Some S3/proxy paths stall or return opaque "Read failed" errors for
    # multipart byte-range requests.  Individual HTTP range requests are a
    # little less aggressive and work across both the direct and proxied
    # Earth Search routes while GDAL still reuses its connection and cache.
    "GDAL_HTTP_MULTIRANGE": "NO", "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
}
CDSE_ID = re.compile(r"(S2[ABC])_MSIL2A_(\d{8})T(\d{6})_N(\d{2})(\d{2})_R\d{3}_T(\w{5})_")
MAX_TIME_OFFSET_S = 1800
# Version 2: the legacy mirror stores harmonised DN (BOA offset already
# subtracted) while still advertising the offset in its band metadata.
SHARD_VERSION = 2


def segment_grid(geometry, cell: int = 10) -> dict[str, Any]:
    """The bounded archive's per-segment grid (see satellite_review)."""
    west, south, east, north = geometry.bounds
    west, south = np.floor(np.array([west, south]) / cell) * cell
    east, north = np.ceil(np.array([east, north]) / cell) * cell
    shape = (int((north - south) / cell), int((east - west) / cell))
    transform = from_origin(west, north, cell, cell)
    inside = geometry_mask([geometry], out_shape=shape, transform=transform, invert=True)
    return {"shape": shape, "transform": transform, "inside": inside}


def scene_key(scene_id: str) -> tuple[str, str, str, str]:
    match = CDSE_ID.match(scene_id)
    if not match:
        raise ValueError(f"unrecognised CDSE scene id {scene_id}")
    platform, date, _, major, minor, tile = match.groups()
    return platform, f"{date[:4]}-{date[4:6]}-{date[6:]}", tile, f"{major}.{minor}"


def item_key(item: dict[str, Any]) -> tuple[str, str, str]:
    properties = item["properties"]
    platform = {"sentinel-2a": "S2A", "sentinel-2b": "S2B", "sentinel-2c": "S2C"}[properties["platform"].lower()]
    tile = f"{properties['mgrs:utm_zone']}{properties['mgrs:latitude_band']}{properties['mgrs:grid_square']}"
    return platform, properties["datetime"][:10], tile


def public_catalogue(bbox: list[float], quarter_start: str, quarter_end: str, cache: Path) -> list[dict[str, Any]]:
    if cache.is_file():
        return json.loads(cache.read_text())
    items: dict[str, dict[str, Any]] = {}
    with requests.Session() as session:
        for collection in COLLECTIONS:
            body: dict[str, Any] | None = {"collections": [collection], "bbox": bbox, "limit": 200,
                                           "datetime": f"{quarter_start}T00:00:00Z/{quarter_end}T23:59:59Z"}
            url = EARTH_SEARCH
            for _ in range(100):
                for attempt in range(5):
                    try:
                        response = session.post(url, json=body, timeout=(30, 180))
                        response.raise_for_status()
                        page = response.json()
                        break
                    except (requests.RequestException, ValueError):
                        if attempt == 4:
                            raise
                        time.sleep(5 * 2 ** attempt)
                for item in page["features"]:
                    items[f"{collection}/{item['id']}"] = {
                        "id": item["id"], "collection": collection, "properties": {
                            key: item["properties"].get(key) for key in (
                                "datetime", "platform", "mgrs:utm_zone", "mgrs:latitude_band", "mgrs:grid_square",
                                "s2:processing_baseline", "eo:cloud_cover", "s2:product_uri", "s2:datatake_id",
                                "earthsearch:boa_offset_applied")},
                        "assets": {key: {field: item["assets"][key].get(field) for field in ("href", "file:checksum", "raster:bands")}
                                   for key, _, _ in ASSETS if key in item["assets"]},
                    }
                link = next((link for link in page.get("links", []) if link["rel"] == "next"), None)
                if link is None:
                    break
                url, body = link["href"], link.get("body")
            else:
                raise ValueError("public catalogue pagination limit exceeded")
    result = sorted(items.values(), key=lambda item: (item["collection"], item["id"]))
    cache.parent.mkdir(parents=True, exist_ok=True)
    write_json(cache, result)
    return result


def _uri(item: dict[str, Any]) -> str:
    return (item["properties"].get("s2:product_uri") or "").removesuffix(".SAFE")


def match_scene(scene: dict[str, Any], index: dict[tuple[str, str, str], list[dict[str, Any]]],
                accept_other_processing: bool = False) -> tuple[dict[str, Any] | None, str]:
    """Find the public copy of one catalogued product.

    "exact" means the public item names the same ESA product (same processing
    run). "other_processing" means the same acquisition (platform, datatake
    start, relative orbit and tile) from a different ESA processing run, used
    only when explicitly accepted. Otherwise the scene is unmatched.
    """
    scene_id = scene["scene_id"]
    platform, date, tile, _ = scene_key(scene_id)
    acquired = datetime.fromisoformat(scene["acquisition_utc"].replace("Z", "+00:00"))
    candidates = []
    for item in index.get((platform, date, tile), []):
        offset = abs((datetime.fromisoformat(item["properties"]["datetime"].replace("Z", "+00:00")) - acquired).total_seconds())
        readable = all(key in item["assets"] and str(item["assets"][key].get("href", "")).startswith("https://")
                       and str(item["assets"][key]["href"]).endswith(".tif") for key, _, _ in ASSETS)
        if offset <= MAX_TIME_OFFSET_S and readable:
            candidates.append(item)
    exact = [item for item in candidates if _uri(item) == scene_id]
    if exact:
        return exact[0], "exact"
    # Legacy items carry no product id; platform, date and tile then identify
    # the acquisition. Items with an id must share datatake start, orbit and tile.
    same = [item for item in candidates
            if not _uri(item) or (_uri(item)[:26] == scene_id[:26] and _uri(item)[33:44] == scene_id[33:44])]
    if not same:
        return None, "no public COG of the same acquisition"
    if not accept_other_processing:
        return None, "public copy is a different ESA processing of the same acquisition"
    same.sort(key=lambda item: (item["collection"] == "sentinel-2-c1-l2a",
                                item["properties"]["s2:processing_baseline"] or ""), reverse=True)
    return same[0], "other_processing"


def _scaling(asset: dict[str, Any], baseline: str, offset_applied: bool = False) -> tuple[int, int]:
    """Integer BOA offset and quantification that reproduce native reflectance.

    Native L2A (baseline >= 04.00) stores DN = 10000 * reflectance + 1000.
    Collection-1 COGs keep native DN. The legacy mirror marks items whose DN
    were already harmonised (offset subtracted) with
    earthsearch:boa_offset_applied; those need no further offset.
    """
    if float(baseline) < 4.0:
        # Before baseline 04.00 (25 January 2022) L2A had no BOA offset:
        # reflectance = DN / 10000, the same physical quantity.
        return 0, 10000
    band = asset["raster:bands"][0]
    quantification = round(1 / float(band["scale"]))
    if quantification != 10000:
        raise ValueError("unexpected public reflectance scaling")
    if offset_applied:
        return 0, quantification
    if round(float(band["offset"]) / float(band["scale"])) != -1000:
        raise ValueError("unexpected public reflectance scaling")
    return -1000, quantification


def _refresh_scaling(assets: dict[str, Any], item: dict[str, Any]) -> None:
    applied = bool(item["properties"].get("earthsearch:boa_offset_applied"))
    for key, band, _ in ASSETS:
        if key != "scl":
            assets[band]["boa_offset"], assets[band]["boa_quantification"] = _scaling(
                item["assets"][key], item["properties"]["s2:processing_baseline"], applied)
            assets[band]["public_offset_applied"] = applied


def read_scene(item: dict[str, Any], segments: list[str], grids: dict[str, dict[str, Any]], crs) -> dict[str, Any]:
    """Read every listed segment window of one product; DN and SCL stay lossless."""
    baseline = item["properties"]["s2:processing_baseline"]
    windows: dict[str, dict[str, np.ndarray]] = {segment: {} for segment in segments}
    assets: dict[str, Any] = {}
    with rasterio.Env(**GDAL_ENV):
        for key, band, resolution in ASSETS:
            asset = item["assets"][key]
            try:
                with rasterio.open(asset["href"]) as src:
                    if (src.count != 1 or src.crs is None or not src.crs.is_projected
                            or not np.allclose(src.res, resolution) or src.transform.b != 0 or src.transform.d != 0):
                        raise ValueError("unexpected native raster grid")
                    record = {"asset": asset["href"], "remote": True, "sha256": None,
                              "file_checksum": asset.get("file:checksum"), "crs": str(src.crs),
                              "transform": list(src.transform), "width": src.width, "height": src.height,
                              "nodata": src.nodata, "resolution": resolution}
                    assets[band] = record
                    for segment in segments:
                        grid = grids[segment]
                        with WarpedVRT(src, crs=crs, transform=grid["transform"], width=grid["shape"][1],
                                       height=grid["shape"][0], src_nodata=0, nodata=0,
                                       resampling=Resampling.nearest) as vrt:
                            windows[segment][band] = vrt.read(1)
            except Exception as exc:
                raise RuntimeError(f"{item['id']} {band} COG read failed: {exc}") from exc
    for segment in segments:
        if not np.isin(windows[segment]["SCL_20m"], np.arange(12)).all():
            raise ValueError("invalid SCL category")
    _refresh_scaling(assets, item)
    return {"windows": windows, "assets": assets}


def _write_composite(directory: Path, label: str, bands: list[np.ndarray], grid: dict[str, Any], crs) -> None:
    shape = grid["shape"]
    with NamedTemporaryFile(dir=directory, suffix=".tif", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with rasterio.open(temporary, "w", driver="GTiff", width=shape[1], height=shape[0], count=3, dtype="float32",
                           crs=crs, transform=grid["transform"], nodata=np.nan, compress="deflate", predictor=3) as raster:
            raster.write(np.stack(bands).astype("float32"))
            raster.descriptions = ("B04 BOA reflectance", "B08 BOA reflectance", "B11 BOA reflectance")
        temporary.replace(directory / f"{label}.tif")
    finally:
        temporary.unlink(missing_ok=True)


def build_cog_quarter(config: dict[str, Any], root: Path, corridor: str, quarter: str,
                      workers: int = 8, accept_other_processing: bool = False, log=print) -> dict[str, Any]:
    output = root / config["paths"]["outputs"] / "satellite"
    base = output / "cog_archive_review"
    inventory = json.loads((output / "archive_inventory" / corridor / f"{quarter}.json").read_text())
    if inventory["summary"]["status"] != "catalogue_complete":
        raise ValueError("catalogue inventory incomplete")
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m")
    buffers = buffers[buffers.corridor_id == corridor].set_index("segment_id")
    crs = buffers.crs
    if crs.to_epsg() != 32639:
        raise ValueError("buffers must be EPSG:32639")
    grids = {segment: segment_grid(geometry) for segment, geometry in buffers.geometry.items()}
    settings_digest = sha256(root / "data/processed/geometry.gpkg")
    start, end = inventory["query"]["datetime"][:10], inventory["query"]["datetime"].split("/")[1][:10]
    catalogue = public_catalogue(inventory["query"]["bbox"], start, end, base / "_catalogue" / corridor / f"{quarter}.json")
    index: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in catalogue:
        index[item_key(item)].append(item)

    shard_dir = root / "data/interim/cog_archive" / corridor / quarter
    shard_dir.mkdir(parents=True, exist_ok=True)
    scenes = sorted(inventory["scenes"], key=lambda scene: scene["acquisition_utc"])
    audits: dict[str, dict[str, Any]] = {}
    jobs = []
    for scene in scenes:
        segments = [segment for segment in scene["segment_ids"] if segment in grids]
        item, outcome = match_scene(scene, index, accept_other_processing)
        audit = {"scene_id": scene["scene_id"], "acquisition_utc": scene["acquisition_utc"],
                 "cdse_item_url": scene["item_url"], "cdse_baseline": scene_key(scene["scene_id"])[3],
                 "backend": "earth_search_cog"}
        audits[scene["scene_id"]] = audit
        if item is None:
            audit.update(status="failed", error_message=outcome, request_stage="public catalogue match")
            continue
        audit.update(source_item=item["id"], source_collection=item["collection"],
                     source_baseline=item["properties"]["s2:processing_baseline"],
                     source_acquisition_utc=item["properties"]["datetime"], source_product_uri=_uri(item) or None,
                     processing_match=outcome)
        shard = shard_dir / f"{scene['scene_id']}.npz"
        meta = shard.with_suffix(".json")
        if shard.is_file() and meta.is_file():
            saved = json.loads(meta.read_text())
            if saved.get("geometry_sha256") == settings_digest and saved.get("shard_sha256") == sha256(shard):
                if saved.get("version") != SHARD_VERSION:
                    # Windows hold raw DN; only the recorded scaling depends on the version.
                    _refresh_scaling(saved["audit"]["assets"], item)
                    saved["version"] = SHARD_VERSION
                    write_json(meta, saved)
                audit.update(saved["audit"])
                continue
        jobs.append((scene, item, segments, shard, meta, audit))

    def run(job):
        scene, item, segments, shard, meta, audit = job
        last = None
        for attempt in range(3):
            try:
                result = read_scene(item, segments, grids, crs)
                arrays = {}
                for segment, bands in result["windows"].items():
                    arrays[f"{segment}__dn"] = np.stack([bands["B04_10m"], bands["B08_10m"], bands["B11_20m"]])
                    arrays[f"{segment}__scl"] = bands["SCL_20m"]
                with NamedTemporaryFile(dir=shard.parent, suffix=".npz", delete=False) as handle:
                    temporary = Path(handle.name)
                    np.savez_compressed(handle, **arrays)
                temporary.replace(shard)
                saved_audit = {"status": "validated", "assets": result["assets"], "segments_read": len(segments),
                               "attempts": attempt + 1}
                write_json(meta, {"version": SHARD_VERSION, "geometry_sha256": settings_digest,
                                 "shard_sha256": sha256(shard), "audit": saved_audit})
                audit.update(saved_audit)
                return scene["scene_id"], None
            except Exception as exc:  # recorded per scene; the quarter stays partial
                last = exc
                if attempt < 2:
                    time.sleep(5 * 2 ** attempt)
        audit.update(status="failed", error_type=type(last).__name__, error_message=str(last)[:300],
                     request_stage="public COG window read", attempts=3)
        return scene["scene_id"], last

    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(run, job) for job in jobs]
        for future in as_completed(futures):
            scene_id, error = future.result()
            done += 1
            if error is not None or done % 10 == 0 or done == len(jobs):
                log(f"{corridor} {quarter}: {done}/{len(jobs)} scenes read" + (f"; {scene_id} failed: {error}" if error else ""))

    by_segment: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for scene in scenes:
        for segment in scene["segment_ids"]:
            if segment in grids:
                by_segment[segment].append(scene)
    year = quarter[:4]
    summary = {"corridor_id": corridor, "quarter": quarter, "segments": len(grids), "complete": 0, "partial": 0,
               "accept_other_processing": accept_other_processing,
               "scenes_other_processing": sum(audit.get("processing_match") == "other_processing" for audit in audits.values()),
               "no_scenes": 0, "scenes_catalogued": len(scenes),
               "scenes_failed": sum(audit.get("status") == "failed" for audit in audits.values())}
    for segment, grid in sorted(grids.items()):
        listed = by_segment.get(segment, [])
        if not listed:
            summary["no_scenes"] += 1
            continue
        directory = base / segment / quarter
        directory.mkdir(parents=True, exist_ok=True)
        inside = grid["inside"]
        entries, masks, stacks, segment_audits = [], [], [], []
        for scene in listed:
            audit = dict(audits[scene["scene_id"]])
            if audit.get("status") == "validated":
                with np.load(shard_dir / f"{scene['scene_id']}.npz", allow_pickle=False) as data:
                    dn, scl = data[f"{segment}__dn"], data[f"{segment}__scl"]
                offset = audit["assets"]["B04_10m"]["boa_offset"]
                quantification = audit["assets"]["B04_10m"]["boa_quantification"]
                valid = inside & np.isin(scl, list(DEFAULT_VALID_SCL)) & (dn != 0).all(axis=0)
                reflectance = (dn.astype("float32") + offset) / quantification
                audit.update(valid_pixels=int(valid.sum()))
                entries.append(scene["scene_id"])
                masks.append(valid)
                stacks.append(reflectance)
            segment_audits.append(audit)
        write_json(directory / "scene_audit.json", segment_audits)
        label = f"{segment}_{year}Q{quarter[-1]}"
        row = {"segment_id": segment, "quarter": quarter, "status": "partial", "scenes_validated": len(entries),
               "scenes_expected": len(listed), "buffer_pixels": int(inside.sum()), "observed_pixels": 0,
               "valid_fraction": 0.0}
        if entries:
            bands = [quarterly_median([stack[band] for stack in stacks], masks)[0] for band in range(3)]
            observed = np.any(masks, axis=0)
            _write_composite(directory, label, bands, grid, crs)
            write_json(directory / f"{label}_sources.json", {
                "scene_ids": entries, "composite_sha256": sha256(directory / f"{label}.tif"),
                "backend": "earth_search_cog", "geometry_sha256": settings_digest,
            })
            row.update(observed_pixels=int(observed.sum()), valid_fraction=float(observed.sum() / inside.sum()))
        row["status"] = "complete" if len(entries) == len(listed) else "partial"
        row["processing_substitutions"] = sum(audit.get("processing_match") == "other_processing"
                                              for audit in segment_audits if audit.get("status") == "validated")
        summary[row["status"]] += 1
        write_csv(directory / "coverage.csv", [row], list(row))
    # Per-scene windows are kept for the repeatability analysis (disjoint
    # scene halves per quarter); they are transient and outside outputs/.
    summary["scene_windows"] = str(shard_dir.relative_to(root))
    write_json(base / "_runs" / corridor / f"{quarter}.json", {**summary, "scenes": list(audits.values())})
    return summary
