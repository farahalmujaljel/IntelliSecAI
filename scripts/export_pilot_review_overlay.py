"""Render review overlays from the currently published pilot composites."""
import geopandas as gpd
import matplotlib.pyplot as plt
import rasterio

from mheel.io import load_config


def main():
    config, root = load_config("configs/project.json")
    base = root / config["paths"]["outputs"] / "satellite" / "reference_review"
    output = base / "overlays"
    output.mkdir(parents=True, exist_ok=True)
    segment = config["pilot"]["corridor_id"] + "-s0001"
    buffers = gpd.read_file(root / "data/processed/geometry.gpkg", layer="buffers_200m")
    selected = buffers[buffers.segment_id == segment]
    for path in sorted(base.glob(f"{segment}_*.tif")):
        png = path.with_name(f"{path.stem}_false_color.png")
        if not png.exists():
            continue
        with rasterio.open(path) as raster:
            west, south, east, north = raster.bounds
            outline = selected.to_crs(raster.crs)
        figure, axis = plt.subplots(figsize=(7, 5), layout="constrained")
        axis.imshow(plt.imread(png), extent=(west, east, south, north))
        outline.boundary.plot(ax=axis, edgecolor="#ffdf69", linewidth=1)
        axis.set(title=path.stem + " | internal review",
                 xlabel="Projected easting (m)", ylabel="Projected northing (m)")
        figure.savefig(output / f"{path.stem}_buffer.png", dpi=180)
        plt.close(figure)


if __name__ == "__main__":
    main()
