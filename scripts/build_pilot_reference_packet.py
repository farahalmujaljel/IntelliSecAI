"""Export geographic sample anchors for internal review of published pilot composites."""
import geopandas as gpd
import argparse
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform

from mheel.io import load_config, sha256, write_csv


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", action="store_true")
    args = parser.parse_args()
    config, root = load_config("configs/project.json")
    satellite = root / config["paths"]["outputs"] / "satellite"
    review = satellite / "reference_review"
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m")
    samples = []
    composites = {path.stem: path for path in (satellite / "exploratory_q2").glob("*.tif")}
    composites.update({path.stem: path for path in review.glob("*.tif")})
    paths = (list((satellite / "archive_review").glob("*/*/*.tif"))
             + list((satellite / "bounded_archive_review").glob("*/*/*.tif"))) if args.archive else composites.values()
    for path in sorted(paths):
        segment = path.stem.rsplit("_", 1)[0]
        selected = buffers[buffers.segment_id == segment]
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
                        "corridor_id": selected.corridor_id.iloc[0], "segment_id": segment,
                        "quarter": quarter, "longitude": lon[0], "latitude": lat[0],
                        "pixel_row": row, "pixel_column": column,
                        "composite_observed": bool(observed[row, column]),
                        "composite_source": str(path.relative_to(root)), "composite_sha256": digest,
                        "evidence_type": "internal_qa", "reference_source": "",
                        "reference_acquisition_date": "", "label": "", "confidence": "", "annotator": "",
                    })
    if not samples:
        raise SystemExit("no published pilot composite sample anchors")
    output = satellite / "archive_review" / "review_samples.csv" if args.archive else review / "pilot_review_samples.csv"
    write_csv(output, samples, list(samples[0]))
    print(f"{len(samples)} review anchors: {output}")


if __name__ == "__main__":
    main()
