"""Generate the preliminary Salwa Q1 review from the complete local archive."""
import json
from pathlib import Path
import warnings

import geopandas as gpd
import matplotlib
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from shapely.geometry import Point

from mheel.imagery import provisional_sand_rule, quarterly_median, scl_valid_mask
from mheel.io import load_config, read_csv, sha256, write_csv, write_json

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch


def main():
    config, root = load_config("configs/project.json")
    out = root / config["paths"]["outputs"]
    satellite = out / "satellite"
    segment, quarter = "ahsa_salwa-s0001", "2021Q1"
    label = f"{segment}_{quarter}"
    source = satellite / "bounded_archive_review" / segment / quarter
    destination = out / "review/salwa_s0001_2021Q1_preliminary"
    title = "Preliminary result for review"
    coverage, = read_csv(source / "coverage.csv")
    status = json.loads((satellite / "salwa_q1_resume_status.json").read_text())
    assert status["status"] == coverage["status"] == "complete"
    assert (int(coverage["scenes_validated"]), int(coverage["scenes_expected"]),
            status["validated"], status["required"]) == (29, 29, 29, 29)
    assert (int(coverage["buffer_pixels"]), int(coverage["observed_pixels"])) == (3974, 3974)
    inventory = json.loads((satellite / "archive_inventory/ahsa_salwa/2021Q1.json").read_text())
    expected = {r["scene_id"] for r in inventory["scenes"] if segment in r["segment_ids"]}
    audit = json.loads((source / "scene_audit.json").read_text())
    provenance = json.loads((source / f"{label}_sources.json").read_text())
    assert len(audit) == len(expected) == len(provenance["scene_ids"]) == 29
    assert {r["scene_id"] for r in audit if r["status"] == "validated"} == expected == set(provenance["scene_ids"])
    tif = source / f"{label}.tif"
    assert sha256(tif) == provenance["composite_sha256"]
    with rasterio.open(tif) as raster:
        bands = raster.read()
        shape, crs, transform, profile = raster.shape, raster.crs, raster.transform, raster.profile
        assert raster.descriptions == ("B04 BOA reflectance", "B08 BOA reflectance", "B11 BOA reflectance")
        assert raster.res == (10, 10) and crs.is_projected and np.isnan(raster.nodata)
    geometry = root / "data/processed/geometry.gpkg"
    buffer = gpd.read_file(geometry, layer="buffers_200m").set_index("segment_id").loc[[segment]]
    assert buffer.crs == crs
    polygon = buffer.geometry.iloc[0]
    inside = geometry_mask([polygon], shape, transform, invert=True)
    scenes, masks = [], []
    for entry in audit:
        crop = source / "crops" / f'{entry["scene_id"]}.npz'
        saved = json.loads(crop.with_suffix(".json").read_text())
        settings = saved["settings"]
        assert sha256(crop) == saved["crop_sha256"] == entry["crop_sha256"]
        assert tuple(settings["shape"]) == shape and settings["crs"] == str(crs)
        assert settings["transform"] == list(transform) and settings["buffer_geometry"] == polygon.wkb_hex
        assert settings["valid_scl"] == [4, 5, 6, 7] and settings["resampling"] == "nearest"
        for key in ("B04_10m", "B08_10m", "B11_20m"):
            asset = entry["assets"][key]
            assert (asset["boa_offset"], asset["boa_quantification"]) == (-1000, 10000)
        with np.load(crop, allow_pickle=False) as data:
            assert not (data["valid"] & ~(inside & scl_valid_mask(data["scl"]))).any()
            scenes.append(data["bands"])
            masks.append(data["valid"])
    observed = np.any(masks, axis=0)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="All-NaN slice encountered")
        for index in range(3):
            replay = quarterly_median([scene[index] for scene in scenes], masks)[0]
            assert np.array_equal(replay, bands[index], equal_nan=True)
    assert int(inside.sum()) == int(observed.sum()) == 3974
    assert np.array_equal(observed, np.isfinite(bands).all(axis=0))
    assert not (observed & ~inside).any()
    classes = provisional_sand_rule(*bands, observed)
    valid = observed & np.isfinite(classes["ndvi"]) & np.isfinite(classes["brightness"])
    classified = np.full(shape, 255, dtype=np.uint8)
    classified[inside] = 0
    classified[valid & classes["non_sand"]] = 1
    classified[valid & classes["sand"]] = 2
    destination.mkdir(parents=True, exist_ok=True)
    map_path = destination / "classified.tif"
    profile.update(count=1, dtype="uint8", nodata=255, compress="lzw")
    with rasterio.open(map_path, "w", **profile) as raster:
        raster.write(classified, 1)
        raster.update_tags(status=title, classes="0=excluded, 1=non-sand, 2=sand, 255=outside buffer")
    with rasterio.open(map_path) as raster:
        saved = raster.read(1)
        assert (raster.crs, raster.transform, raster.nodata) == (crs, transform, 255)
    assert np.array_equal(saved, classified)
    sand, non_sand, excluded = (int((saved == value).sum()) for value in (2, 1, 0))
    assert sand + non_sand + excluded == int(inside.sum())
    summary = dict(status=title, segment=segment, quarter=quarter, validated_scenes=29,
                   buffer_pixels=int(inside.sum()), observed_pixels=int(observed.sum()),
                   valid_classified_pixels=sand + non_sand, sand_pixels=sand, non_sand_pixels=non_sand,
                   excluded_pixels=excluded, outside_buffer_pixels=int((saved == 255).sum()),
                   sand_cover_percent=100 * sand / (sand + non_sand),
                   independent_validation="pilot validation pending", sand_precision="", sand_recall="")
    write_csv(destination / "counts.csv", [summary], list(summary))

    road = gpd.read_file(geometry, layer="segments_1km").set_index("segment_id").loc[[segment]].to_crs(crs).geometry.iloc[0]
    rng = np.random.default_rng(202101)
    points, key = [], []
    candidates = []
    for code in (1, 2):
        population = np.argwhere(saved == code)
        picks = rng.choice(len(population), min(30, len(population)), replace=False)
        candidates.extend((int(r), int(c), code, len(population), len(picks)) for r, c in population[picks])
    for index in rng.permutation(len(candidates)):
        r, c, code, population, sampled = candidates[index]
        x, y = rasterio.transform.xy(transform, r, c)
        point = Point(x, y)
        sample_id = f"S{len(points) + 1:03d}"
        points.append(dict(sample_id=sample_id, row=r, column=c, easting=x, northing=y, geometry=point))
        neighborhood = saved[max(r-1, 0):r+2, max(c-1, 0):c+2]
        key.append(dict(sample_id=sample_id, map_code=code, stratum_pixels=population,
                        stratum_sampled=sampled, expansion_weight=population / sampled,
                        class_boundary=bool((neighborhood == (3-code)).any()),
                        pavement_review=bool(point.distance(road) <= 20),
                        bright_bare_soil_review=bool(classes["brightness"][r, c] >= 0.12
                                                     and classes["ndvi"][r, c] <= 0.2)))
    sample = gpd.GeoDataFrame(points, crs=crs)
    sample.to_crs("EPSG:4326").to_file(destination / "review_sample.geojson", driver="GeoJSON")
    write_csv(destination / "sampler_key.csv", key, list(key[0]))
    blank = [dict(sample_id=p["sample_id"], longitude=geom.x, latitude=geom.y, reference_label="",
                  reference_source="", acquisition_date="", resolution_m="", annotator="", notes="")
             for p, geom in zip(points, sample.to_crs("EPSG:4326").geometry, strict=True)]
    labeling = destination / "reference_labels.csv"
    if not labeling.exists():
        write_csv(labeling, blank, list(blank[0]))

    colors = ["#666b74", "#296784", "#ebb36a", "#f4f3ef"]
    display = np.where(saved == 255, 3, saved)
    false_color = np.clip(np.nan_to_num(bands[[2, 1, 0]].transpose(1, 2, 0)) / 0.45, 0, 1)
    false_color[~inside] = 0.95
    fig, axes = plt.subplots(1, 2, figsize=(10, 5), layout="constrained")
    fig.suptitle(f"{title}\nAl-Ahsa–Salwa s0001 | 2021 Q1", weight="bold")
    axes[0].imshow(false_color)
    axes[0].set_title("SWIR1 / NIR / red composite")
    axes[1].imshow(display, cmap=ListedColormap(colors), vmin=0, vmax=3, interpolation="nearest")
    axes[1].set_title(f"Mapped sand cover: {summary['sand_cover_percent']:.2f}% of valid pixels")
    for ax in axes:
        ax.set_axis_off()
    axes[1].legend(handles=[Patch(facecolor=c, label=s) for c, s in zip(
        colors, ("Excluded", "Non-sand", "Sand", "Outside buffer"), strict=True)],
        loc="upper center", bbox_to_anchor=(0.5, -0.03), ncol=2, frameon=False)
    fig.savefig(destination / "comparison.png", dpi=180)
    plt.close(fig)

    complete = {(r["segment_id"], r["quarter"]) for folder in ("archive_review", "bounded_archive_review")
                for path in (satellite / folder).glob("*/*/coverage.csv") for r in read_csv(path)
                if r["status"] == "complete" and int(r["scenes_validated"]) == int(r["scenes_expected"]) > 0
                and r["segment_id"].startswith(("ahsa_salwa-", "abqaiq_salasil-"))}
    from mheel.quarters import next_quarter
    pairs = sorted((s, q, next_quarter(q)) for s, q in complete if (s, next_quarter(q)) in complete)
    target = config["target"]
    assert target["version"].endswith("unfrozen") and not target.get("approval_artifact")
    write_json(destination / "eligibility_audit.json", dict(
        q1_processing="complete", sand_cover_estimation="complete_preliminary",
        independent_validation="pending", formal_mapping_signoff="pending",
        chronological_forecasting="blocked", eligible_forecasting_rows=0,
        complete_segment_quarters=sorted(complete), adjacent_complete_pairs=pairs,
        previous_audit="outputs/salwa_abqaiq_offline_audit.txt",
        blockers=["No approved label version, parameters, minimum coverage or approval artifact",
                  "No credible chronological holdout from complete adjacent quarters"]))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
