"""Compare an explicit cached JP2 source window with the production WarpedVRT."""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from xml.etree import ElementTree

from affine import Affine
import numpy as np
import rasterio
from rasterio.transform import array_bounds
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window, from_bounds

from mheel.imagery import scl_valid_mask
from mheel.io import sha256, write_json
from mheel.satellite_review import BANDS


def read(path, grid, windowed):
    crs, transform, shape = grid
    with rasterio.open(path) as src:
        if not windowed:
            with WarpedVRT(src, crs=crs, transform=transform, width=shape[1], height=shape[0],
                           src_nodata=0, nodata=0, resampling=Resampling.nearest) as vrt:
                return vrt.read(1), None
        if src.crs != crs or src.transform.b != 0 or src.transform.d != 0:
            raise ValueError("benchmark requires same CRS and north-up source")
        window = from_bounds(*array_bounds(*shape, transform), transform=src.transform)
        left, top = int(np.floor(window.col_off)) - 1, int(np.floor(window.row_off)) - 1
        right = int(np.ceil(window.col_off + window.width)) + 1
        bottom = int(np.ceil(window.row_off + window.height)) + 1
        window = Window(left, top, right - left, bottom - top).intersection(Window(0, 0, src.width, src.height))
        native = src.read(1, window=window)
        dest = np.zeros(shape, dtype=native.dtype)
        reproject(native, dest, src_transform=src.window_transform(window), src_crs=src.crs, src_nodata=0,
                  dst_transform=transform, dst_crs=crs, dst_nodata=0, resampling=Resampling.nearest)
        return dest, native.nbytes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeats", type=int, default=7)
    args = parser.parse_args()
    checkpoint = json.loads(args.checkpoint.read_text())
    settings, audit = checkpoint["settings"], checkpoint["audit"]
    grid = (rasterio.crs.CRS.from_string(settings["crs"]), Affine(*settings["transform"][:6]),
            tuple(settings["shape"]))
    crop = args.checkpoint.with_suffix(".npz")
    if sha256(crop) != checkpoint["crop_sha256"]:
        raise ValueError("stored crop checksum mismatch")
    assets = {key: Path(value["asset"]) for key, value in audit["assets"].items()}
    if any(sha256(path) != audit["assets"][key]["sha256"] for key, path in assets.items()):
        raise ValueError("cached native checksum mismatch")
    xml = ElementTree.parse(assets["product_metadata"])
    scale = float(xml.findtext(".//BOA_QUANTIFICATION_VALUE"))
    offsets = {int(node.attrib["band_id"]): float(node.text) for node in xml.findall(".//BOA_ADD_OFFSET")}
    times = {False: [], True: []}
    results = {}
    source_bytes = {}
    for iteration in range(args.repeats):
        for windowed in (False, True) if iteration % 2 == 0 else (True, False):
            start = perf_counter()
            readouts = {band: read(assets[band], grid, windowed) for band in BANDS}
            times[windowed].append(perf_counter() - start)
            results[windowed] = {band: values for band, (values, _) in readouts.items()}
            if windowed:
                source_bytes = {band: count for band, (_, count) in readouts.items()}
    with np.load(crop, allow_pickle=False) as saved:
        reference_mask = saved["valid"]
        stored_bands = saved["bands"]
        stored_scl = saved["scl"]
    from rasterio.features import geometry_mask
    from shapely import from_wkb
    inside = geometry_mask([from_wkb(bytes.fromhex(settings["buffer_geometry"]))],
                           out_shape=grid[2], transform=grid[1], invert=True)
    bands = []
    details = {}
    mask = inside.copy()
    for band, (_, band_id) in BANDS.items():
        a, b = results[False][band], results[True][band]
        details[band] = {"different_raw_pixels": int(np.count_nonzero(a != b)),
                         "source_window_array_bytes": source_bytes[band]}
        if band_id is None:
            mask &= scl_valid_mask(b)
        else:
            details[band].update(boa_quantification=scale, boa_offset=offsets[band_id],
                                 scaling_matches_provenance=(audit["assets"][band]["boa_quantification"] == scale
                                                             and audit["assets"][band]["boa_offset"] == offsets[band_id]))
            bands.append((b.astype("float32") + offsets[band_id]) / scale)
            mask &= b != 0
    scl_equal = np.array_equal(results[True]["SCL_20m"], stored_scl)
    reflectance_equal = np.array_equal(np.stack(bands), stored_bands)
    mask_equal = np.array_equal(mask, reference_mask)
    equivalent = bool(scl_equal and reflectance_equal and mask_equal
                      and all(row["different_raw_pixels"] == 0 and row.get("scaling_matches_provenance", True)
                              for row in details.values()))
    write_json(args.output, {"scene_id": audit["scene_id"], "repeats": args.repeats,
        "grid": {"crs": settings["crs"], "shape": settings["shape"], "transform": settings["transform"]},
        "same_destination_grid_by_construction": True, "bands": details,
        "exact_stored_scl": bool(scl_equal), "exact_stored_reflectance": bool(reflectance_equal),
        "exact_stored_valid_mask": bool(mask_equal), "valid_pixels": int(mask.sum()),
        "equivalent": equivalent, "warped_vrt_median_seconds": median(times[False]),
        "explicit_window_median_seconds": median(times[True]),
        "network_bytes_both_routes": 0, "cached_native_band_file_bytes": sum(assets[key].stat().st_size for key in BANDS),
        "byte_count_note": "source window array bytes describe decoded pixels, not physical JP2 reads",
    })


if __name__ == "__main__":
    main()
