"""Export geographic sample anchors for internal review of published pilot composites."""
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform

from mheel.io import load_config, sha256, write_csv


def main():
    config, root = load_config("configs/project.json")
    segment = config["pilot"]["corridor_id"] + "-s0001"
    review = root / config["paths"]["outputs"] / "satellite/reference_review"
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m")
    selected = buffers[buffers.segment_id == segment]
    samples = []
    for path in sorted(review.glob(f"{segment}_*.tif")):
        quarter = path.stem.rsplit("_", 1)[1]
        digest = sha256(path)
        with rasterio.open(path) as raster:
            geometry = selected.to_crs(raster.crs)
            inside = geometry_mask(geometry.geometry, out_shape=raster.shape, transform=raster.transform, invert=True)
            observed = np.isfinite(raster.read()).all(axis=0)
            for row in range(4, raster.height, 8):
                for column in range(4, raster.width, 8):
                    if not inside[row, column]:
                        continue
                    x, y = raster.xy(row, column)
                    lon, lat = transform(raster.crs, "EPSG:4326", [x], [y])
                    samples.append({
                        "sample_id": f"{path.stem}:{row}:{column}:{digest[:12]}",
                        "sample_group": segment, "split": "development",
                        "corridor_id": config["pilot"]["corridor_id"], "segment_id": segment,
                        "quarter": quarter, "longitude": lon[0], "latitude": lat[0],
                        "pixel_row": row, "pixel_column": column,
                        "composite_observed": bool(observed[row, column]),
                        "composite_source": str(path.relative_to(root)), "composite_sha256": digest,
                        "evidence_type": "internal_qa", "reference_source": "",
                        "reference_acquisition_date": "", "label": "", "confidence": "", "annotator": "",
                    })
    if not samples:
        raise SystemExit("no published pilot composite sample anchors")
    output = review / "pilot_review_samples.csv"
    write_csv(output, samples, list(samples[0]))
    print(f"{len(samples)} review anchors: {output}")


if __name__ == "__main__":
    main()
