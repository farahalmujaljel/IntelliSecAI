"""Native Sentinel-2 acquisition and review composites for the configured pilot."""
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import Resampling
from rasterio.vrt import WarpedVRT
import requests

from .cdse_odata import OData, credentials
from .imagery import provisional_sand_rule, quarterly_median, scl_valid_mask
from .io import read_csv, sha256, write_csv, write_json

BANDS = {"B04_10m": (10, 3), "B08_10m": (10, 7), "B11_20m": (20, 11), "SCL_20m": (20, None)}


def build_satellite_review(config, root, limit=None, quick_q2=False):
    login = credentials()
    if not login:
        raise RuntimeError("CDSE Keychain login unavailable")
    client = OData(login)
    pilot = config["pilot"]
    segment = pilot["corridor_id"] + "-s0001"
    output = root / config["paths"]["outputs"] / "satellite"
    review = output / ("exploratory_q2" if quick_q2 else "reference_review")
    review.mkdir(parents=True, exist_ok=True)
    cache = root / config["paths"]["satellite"] / "odata"
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m")
    selected = buffers.loc[buffers.segment_id == segment]
    geometry = selected.geometry.iloc[0]
    crs = selected.crs
    cell = 10
    west, south, east, north = geometry.bounds
    west, south = np.floor(np.array([west, south]) / cell) * cell
    east, north = np.ceil(np.array([east, north]) / cell) * cell
    shape = (int((north - south) / cell), int((east - west) / cell))
    transform = from_origin(west, north, cell, cell)
    inside = geometry_mask([geometry], out_shape=shape, transform=transform, invert=True)
    dates = (pilot["start"], pilot["end"])
    rows = [row for row in read_csv(output / "pilot_scene_inventory.csv")
            if row["segment_id"] == segment and dates[0] <= row["acquisition_utc"][:10] <= dates[1]]
    if quick_q2:
        # The full writer works chronologically. Select the designated Q2 review scene.
        rows = [row for row in rows if row["scene_id"] == "S2A_MSIL2A_20240406T071621_N0510_R006_T39RUJ_20240406T105752"]
    scenes = defaultdict(list)
    audits = []
    for index, row in enumerate(rows):
        if limit is not None and index >= limit:
            break
        scene = row["scene_id"]
        audit = {"scene_id": scene, "acquisition_utc": row["acquisition_utc"]}
        audits.append(audit)
        try:
            name = scene + ".SAFE"
            response = requests.get(row["item_url"], timeout=30)
            response.raise_for_status()
            item = response.json()
            if item["id"] != scene or not row["acquisition_utc"].startswith(
                f"{scene[11:15]}-{scene[15:17]}-{scene[17:19]}"
            ):
                raise ValueError("STAC identity or acquisition date mismatch")
            product = client.resolve(name)
            audit.update(product_uuid=product, assets={})
            assets = {}
            for band in (*BANDS, "product_metadata"):
                href = item["assets"][band]["href"]
                target = cache / product / Path(href).name
                if not target.exists():
                    client.download(client.url(product, name, href), target)
                assets[band] = target
                audit["assets"][band] = {"sha256": sha256(target), "asset": str(target.relative_to(root))}
            xml = ElementTree.parse(assets["product_metadata"])
            scale = float(xml.findtext(".//BOA_QUANTIFICATION_VALUE"))
            offsets = {int(node.attrib["band_id"]): float(node.text)
                       for node in xml.findall(".//BOA_ADD_OFFSET")}
            if not np.isfinite(scale) or scale <= 0:
                raise ValueError("invalid BOA quantification")
            values = {}
            valid = inside.copy()
            native = {}
            for band, (resolution, band_id) in BANDS.items():
                with rasterio.open(assets[band]) as src:
                    if (src.count != 1 or src.crs is None or not src.crs.is_projected
                            or not np.allclose(src.res, resolution)
                            or src.transform.b != 0 or src.transform.d != 0):
                        raise ValueError("unexpected native raster grid")
                    native[band] = (src.crs, tuple(src.bounds))
                    audit["assets"][band].update(crs=str(src.crs), transform=list(src.transform),
                                                  width=src.width, height=src.height, nodata=src.nodata,
                                                  resolution=resolution)
                    with WarpedVRT(src, crs=crs, transform=transform, width=shape[1], height=shape[0],
                                   src_nodata=0, nodata=0, resampling=Resampling.nearest) as vrt:
                        data = vrt.read(1)
                if band_id is None:
                    if not np.isin(data, np.arange(12)).all():
                        raise ValueError("invalid SCL category")
                    valid &= scl_valid_mask(data)
                else:
                    offset = offsets[band_id]
                    valid &= data != 0
                    values[band] = (data.astype("float32") + offset) / scale
                    audit["assets"][band].update(boa_offset=offset, boa_quantification=scale)
            reference_crs, bounds = native["B04_10m"]
            if any(band_crs != reference_crs or not np.allclose(band_bounds, bounds, rtol=0, atol=1)
                   for band_crs, band_bounds in native.values()):
                raise ValueError("native rasters have different footprints")
            quarter = (int(row["acquisition_utc"][5:7]) - 1) // 3 + 1
            scenes[quarter].append((scene, np.stack(list(values.values())), valid))
            audit.update(status="validated", valid_pixels=int(valid.sum()))
        except Exception as exc:
            audit.update(status="failed", error_type=type(exc).__name__)
        write_json(review / "scene_audit.json", audits)

    from matplotlib import image

    coverage = []
    for quarter, entries in sorted(scenes.items()):
        masks = [entry[2] for entry in entries]
        bands = [quarterly_median([entry[1][band] for entry in entries], masks)[0] for band in range(3)]
        valid = np.any(masks, axis=0)
        label = f"{segment}_{dates[0][:4]}Q{quarter}"
        with rasterio.open(review / f"{label}.tif", "w", driver="GTiff", width=shape[1], height=shape[0],
                           count=3, dtype="float32", crs=crs, transform=transform, nodata=np.nan) as raster:
            raster.write(np.stack(bands).astype("float32"))
            raster.descriptions = ("B04 BOA reflectance", "B08 BOA reflectance", "B11 BOA reflectance")
        write_json(review / f"{label}_sources.json", {
            "scene_ids": [entry[0] for entry in entries],
            "composite_sha256": sha256(review / f"{label}.tif"),
        })
        false_color = np.moveaxis(np.nan_to_num(np.stack([bands[2], bands[1], bands[0]])), 0, -1)
        image.imsave(review / f"{label}_false_color.png", np.clip(false_color / 0.45, 0, 1))
        classes = provisional_sand_rule(*bands, valid)
        preview = np.zeros((*shape, 3), dtype=np.uint8)
        preview[inside] = (90, 90, 90)
        preview[classes["non_sand"]] = (38, 108, 141)
        preview[classes["sand"]] = (235, 188, 104)
        image.imsave(review / f"{label}_provisional.png", preview)
        expected = sum((int(row["acquisition_utc"][5:7]) - 1) // 3 + 1 == quarter for row in rows)
        coverage.append({"segment_id": segment, "quarter": label.rsplit("_", 1)[1],
                         "status": "exploratory_single_scene" if quick_q2 else "complete" if len(entries) == expected else "partial",
                         "scenes_validated": len(entries), "scenes_expected": expected,
                         "buffer_pixels": int(inside.sum()), "observed_pixels": int(valid.sum()),
                         "valid_fraction": float(valid.sum() / inside.sum())})
    if coverage:
        write_csv(review / "coverage.csv", coverage, list(coverage[0]))
    return coverage
