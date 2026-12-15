"""Helpers for independent sand reference validation.

Reads exact catalogued Sentinel-2 L2A products from the public COG mirror on a
10 m grid snapped like the archive's segment grids, derives the spectral
features used by the development diagnostics, queries the dated footprint
metadata of the reference basemap, and scores frozen mappers with confusion
counts. Nothing here fits or tunes a mapper.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

from .cog_archive import EARTH_SEARCH, GDAL_ENV, _scaling, _uri
from .imagery import provisional_sand_rule
from .io import sha256, write_json

BANDS = [("blue", "B02", 10), ("green", "B03", 10), ("red", "B04", 10), ("nir", "B08", 10),
         ("swir16", "B11", 20), ("swir22", "B12", 20), ("scl", "SCL", 20)]
VALID_SCL = (4, 5, 6, 7)
ESRI = "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
ESRI_FIELDS = "OBJECTID,SRC_DATE,SRC_RES,SRC_ACC,SRC_DESC,MinMapLevel,MaxMapLevel"


def snapped_grid(bounds: tuple[float, float, float, float], cell: int = 10) -> dict[str, Any]:
    """Grid on multiples of `cell` metres that covers `bounds` (archive convention)."""
    left, bottom, right, top = bounds
    left, bottom = math.floor(left / cell) * cell, math.floor(bottom / cell) * cell
    right, top = math.ceil(right / cell) * cell, math.ceil(top / cell) * cell
    shape = (int(round((top - bottom) / cell)), int(round((right - left) / cell)))
    return {"transform": from_origin(left, top, cell, cell), "shape": shape,
            "bounds": (left, bottom, right, top)}


def exact_item(scene_id: str, lon: float, lat: float, session: requests.Session | None = None,
               accept_other_processing: bool = False) -> dict[str, Any]:
    """The public STAC item that is exactly the catalogued ESA product.

    With `accept_other_processing`, a different ESA processing of the same
    acquisition (platform, datatake start, relative orbit and tile) is used
    when the exact product is not public, as the archive does for 2022-2023;
    the returned item then carries `processing_match: other_processing`.
    """
    day = date(int(scene_id[11:15]), int(scene_id[15:17]), int(scene_id[17:19]))
    body = {"bbox": [lon - 0.001, lat - 0.001, lon + 0.001, lat + 0.001], "limit": 50,
            "datetime": f"{day - timedelta(days=1)}T00:00:00Z/{day + timedelta(days=1)}T23:59:59Z",
            "collections": ["sentinel-2-c1-l2a", "sentinel-2-l2a"]}
    client = session or requests
    response = client.post(EARTH_SEARCH, json=body, timeout=(30, 180))
    response.raise_for_status()
    readable = [item for item in response.json()["features"]
                if all(str(item["assets"].get(key, {}).get("href", "")).startswith("https://")
                       and str(item["assets"].get(key, {}).get("href", "")).endswith(".tif") for key, _, _ in BANDS)]
    for item in readable:
        if _uri(item) == scene_id:
            return {**item, "processing_match": "exact"}
    if accept_other_processing:
        same = [item for item in readable if _uri(item)[:26] == scene_id[:26] and _uri(item)[33:44] == scene_id[33:44]]
        if same:
            same.sort(key=lambda item: item.get("collection") == "sentinel-2-c1-l2a", reverse=True)
            return {**same[0], "processing_match": "other_processing"}
    raise LookupError(f"no exact public COG for {scene_id}")


def read_window(item: dict[str, Any], grid: dict[str, Any], crs: str = "EPSG:32639") -> dict[str, Any]:
    """BOA reflectance (float32) and SCL on `grid`, nearest-neighbour, with provenance."""
    applied = bool(item["properties"].get("earthsearch:boa_offset_applied"))
    baseline = item["properties"]["s2:processing_baseline"]
    arrays, provenance = {}, {}
    height, width = grid["shape"]
    with rasterio.Env(**GDAL_ENV):
        for key, band, resolution in BANDS:
            asset = item["assets"][key]
            with rasterio.open(asset["href"]) as src:
                if not np.allclose(src.res, resolution) or src.transform.b or src.transform.d:
                    raise ValueError("unexpected native raster grid")
                with WarpedVRT(src, crs=crs, transform=grid["transform"], width=width, height=height,
                               src_nodata=0, nodata=0, resampling=Resampling.nearest) as vrt:
                    dn = vrt.read(1)
                record = {"href": asset["href"], "file_checksum": asset.get("file:checksum"),
                          "native_crs": str(src.crs), "native_transform": list(src.transform)[:6]}
                if key == "scl":
                    arrays[key] = dn
                else:
                    offset, quantification = _scaling(asset, baseline, applied)
                    record.update(boa_offset=offset, boa_quantification=quantification)
                    reflectance = (dn.astype("float32") + offset) / quantification
                    arrays[key] = np.where(dn == 0, np.nan, reflectance).astype("float32")
                provenance[band] = record
    arrays["valid"] = np.isin(arrays["scl"], VALID_SCL) & np.all(
        [np.isfinite(arrays[key]) for key, _, _ in BANDS if key != "scl"], axis=0)
    return {"arrays": arrays, "assets": provenance, "item_id": item["id"],
            "processing_match": item.get("processing_match", "exact"),
            "collection": item.get("collection"), "product_uri": _uri(item), "baseline": baseline,
            "public_offset_applied": applied}


def _nd(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    total = a + b
    return np.divide(a - b, total, out=np.full_like(a, np.nan, dtype="float64"), where=total != 0)


def spectral_features(arrays: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Features named as in the development diagnostics.

    red_swir2 is the development table's column of that name (the frozen
    'ndsi' of scripts/check_sand_development.py): (B12 - B04) / (B12 + B04).
    """
    red, nir, blue = arrays["red"], arrays["nir"], arrays["blue"]
    swir16, swir22 = arrays["swir16"], arrays["swir22"]
    return {
        "ndvi": _nd(nir, red),
        "red_swir2": _nd(swir22, red),
        "brightness": (red + nir + swir16) / 3.0,
        "swir16": swir16.astype("float64"),
        "swir_ratio": _nd(swir16, swir22),
        "redness": _nd(red, blue),
        "provisional_sand": provisional_sand_rule(red, nir, swir16, np.ones(red.shape, bool))["sand"],
    }


def confusion(reference: list[str], predicted: list[str], positive: str = "sand") -> dict[str, int]:
    counts = {"tp": 0, "fp": 0, "tn": 0, "fn": 0}
    for truth, guess in zip(reference, predicted, strict=True):
        kind = ("t" if (truth == positive) == (guess == positive) else "f") + ("p" if guess == positive else "n")
        counts[kind] += 1
    return counts


def reference_footprints(bounds_wgs84: tuple[float, float, float, float],
                         session: requests.Session | None = None) -> list[dict[str, Any]]:
    """Dated source footprints of the reference basemap that intersect the box."""
    client = session or requests
    response = client.get(ESRI + "/0/query", timeout=60, params={
        "f": "json", "geometry": ",".join(map(str, bounds_wgs84)), "geometryType": "esriGeometryEnvelope",
        "inSR": 4326, "outSR": 4326, "spatialRel": "esriSpatialRelIntersects",
        "returnGeometry": "true", "outFields": ESRI_FIELDS})
    response.raise_for_status()
    payload = response.json()
    if "features" not in payload:
        raise ValueError(f"reference metadata query failed: {payload.get('error')}")
    return payload["features"]


TILE_ZOOM = 17
MERCATOR_HALF = 20037508.342789244


def export_reference(bounds: tuple[float, float, float, float], pixel_m: float, path: Path,
                     wkid: int = 32639, zoom: int = TILE_ZOOM) -> dict[str, Any]:
    """Save the reference basemap for a projected box at `pixel_m` and return provenance.

    The dynamic export refuses scales finer than about 1.1 m, so the cached
    Web Mercator tiles at `zoom` (about 1.09 m at 25 degrees N for zoom 17; finer zooms return
    "no data" placeholders at the study sites)
    are mosaicked and warped bilinearly onto a `pixel_m` grid in the archive
    CRS. Image pixels then map to UTM by a plain affine transform.
    """
    from io import BytesIO

    from PIL import Image
    from pyproj import Transformer
    from rasterio.warp import reproject

    left, bottom, right, top = bounds
    to_merc = Transformer.from_crs(wkid, 3857, always_xy=True)
    xs, ys = to_merc.transform([left, right, left, right], [bottom, bottom, top, top])
    size = 2 * MERCATOR_HALF / 2 ** zoom
    c0, c1 = int((min(xs) + MERCATOR_HALF) // size) - 1, int((max(xs) + MERCATOR_HALF) // size) + 1
    r0, r1 = int((MERCATOR_HALF - max(ys)) // size) - 1, int((MERCATOR_HALF - min(ys)) // size) + 1
    mosaic = np.zeros((3, (r1 - r0 + 1) * 256, (c1 - c0 + 1) * 256), dtype="uint8")
    digests = []
    with requests.Session() as session:
        for row in range(r0, r1 + 1):
            for col in range(c0, c1 + 1):
                url = f"{ESRI}/tile/{zoom}/{row}/{col}"
                for attempt in range(4):
                    response = session.get(url, timeout=60)
                    if response.ok and response.headers.get("content-type", "").startswith("image/"):
                        break
                else:
                    response.raise_for_status()
                    raise ValueError(f"reference tile {zoom}/{row}/{col} is not an image")
                tile = np.asarray(Image.open(BytesIO(response.content)).convert("RGB"))
                if tile.shape != (256, 256, 3):
                    raise ValueError("reference tile has an unexpected size")
                if len(response.content) < 4000 and tile.std() < 8:
                    raise ValueError(f"reference tile {zoom}/{row}/{col} is a no-data placeholder")
                mosaic[:, (row - r0) * 256:(row - r0 + 1) * 256, (col - c0) * 256:(col - c0 + 1) * 256] = tile.transpose(2, 0, 1)
                digests.append(__import__("hashlib").sha256(response.content).hexdigest())
    source_transform = from_origin(-MERCATOR_HALF + c0 * size, MERCATOR_HALF - r0 * size, size / 256, size / 256)
    width, height = int(round((right - left) / pixel_m)), int(round((top - bottom) / pixel_m))
    target = np.zeros((3, height, width), dtype="uint8")
    for band in range(3):
        reproject(mosaic[band], target[band], src_transform=source_transform, src_crs="EPSG:3857",
                  dst_transform=from_origin(left, top, pixel_m, pixel_m), dst_crs=f"EPSG:{wkid}",
                  resampling=Resampling.bilinear)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(target.transpose(1, 2, 0)).save(path)
    record = {"service": ESRI + "/tile", "zoom": zoom, "tile_rows": [r0, r1], "tile_cols": [c0, c1],
              "tiles_sha256": __import__("hashlib").sha256("".join(digests).encode()).hexdigest(),
              "resampling": "bilinear from EPSG:3857 tiles", "bbox": list(bounds), "wkid": wkid,
              "pixel_m": pixel_m, "size_px": [width, height], "image": path.name, "sha256": sha256(path)}
    write_json(path.with_suffix(".json"), record)
    return record
