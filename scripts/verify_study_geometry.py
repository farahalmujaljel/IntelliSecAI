"""Audit the approved source archive and render the configured study scope."""
import argparse
import json
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np

from mheel.io import load_config, read_csv, sha256, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/paper_2027.json")
    args = parser.parse_args()
    config, root = load_config(args.config)
    processed = root / "data/processed"
    provenance = json.loads((processed / "road_source_provenance.json").read_text())
    assert provenance["drive_folder_id"] == config["sources"]["roads_drive_folder_id"]
    for entry in provenance["files"]:
        expected = config["sources"]["roads"][entry["corridor_id"]]
        assert expected["file_id"] == entry["drive_file_id"]
        assert expected["filename"] == entry["filename"]
        assert sha256(root / config["paths"]["roads"] / entry["filename"]) == entry["sha256"]
    package = processed / "geometry.gpkg"
    segments = gpd.read_file(package, layer="segments_1km")
    buffers = gpd.read_file(package, layer="buffers_200m").set_index("segment_id")
    sources = gpd.read_file(package, layer="source_centerlines").set_index("source_key")
    areas = gpd.read_file(package, layer="source_study_areas")
    assert len(sources) == len(areas) == 4
    assert read_csv(processed / "road_attribute_crosswalk.csv")
    assert segments.segment_id.is_unique and buffers.index.is_unique
    assert set(segments.segment_id) == set(buffers.index)
    assert segments.crs == buffers.crs and segments.crs.to_epsg() == 32639
    assert segments.is_valid.all() and buffers.is_valid.all()
    all_counts = segments.groupby("corridor_id").size().to_dict()
    assert all_counts == {"abqaiq_salasil": 47, "ahsa_riyadh": 328, "ahsa_salwa": 153, "batha_haradh": 261}
    for key, group in segments.groupby("parent_source_key"):
        ordered = group.sort_values("chainage_start_m")
        assert np.isclose(ordered.chainage_start_m.iloc[0], 0)
        assert np.allclose(ordered.chainage_start_m.iloc[1:], ordered.chainage_end_m.iloc[:-1])
        assert np.isclose(ordered.chainage_end_m.iloc[-1], sources.to_crs(segments.crs).loc[key].geometry.length)
        assert np.allclose(ordered.length_m.iloc[:-1], config["geometry"]["segment_length_m"])
    distance = config["geometry"]["buffer_each_side_m"]
    for row in segments.itertuples():
        assert np.isclose(row.geometry.length, row.length_m)
        expected = row.geometry.buffer(distance, cap_style=2)
        assert expected.symmetric_difference(buffers.loc[row.segment_id].geometry).area < 0.01
    active_ids = {item["id"] for item in config["corridors"]}
    active = segments[segments.corridor_id.isin(active_ids)].copy()
    assert set(active.corridor_id) == active_ids
    counts = active.groupby("corridor_id").size().to_dict()
    lengths_m = active.groupby("corridor_id").length_m.sum().to_dict()
    extent = [float(value) for value in active.total_bounds]
    output = root / config["paths"]["outputs"] / "qa"
    stem = "paper_study" if args.config.endswith("paper_2027.json") else "study"
    write_json(output / f"{stem}_geometry_verification.json", {
        "configured_corridors": sorted(active_ids), "counts": counts,
        "lengths_m": lengths_m, "total_segments": int(len(active)),
        "total_length_m": float(active.length_m.sum()), "all_source_counts": all_counts,
        "source_files": provenance["files"], "extent_epsg32639": extent,
        "shortest_segment_m": float(active.length_m.min()),
        "longest_segment_m": float(active.length_m.max()), "buffer_each_side_m": distance,
    })
    fig, ax = plt.subplots(figsize=(6.4, 4.3), layout="constrained")
    labels = {item["id"]: item["name"] for item in config["corridors"]}
    active.assign(corridor=active.corridor_id.map(labels)).plot(
        ax=ax, column="corridor", categorical=True, legend=True, linewidth=1.2,
    )
    ax.set(xlabel="UTM zone 39N easting (m)", ylabel="Northing (m)")
    fig.savefig(output / f"{stem}_area.svg")
    fig.savefig(output / f"{stem}_area.pdf")


if __name__ == "__main__":
    main()
