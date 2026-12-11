"""Prepare and score a spatially held-out, single-date Salwa spot check."""
import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
from affine import Affine
from rasterio.transform import rowcol, xy
from shapely.geometry import Point

from mheel.io import read_csv, sha256, write_csv, write_json


OUT = Path("outputs/review/salwa_s0001_202208_spot_check")
THRESHOLDS = np.linspace(-0.3, 0.3, 61)


def metrics(truth, prediction):
    tp = int((truth & prediction).sum())
    fp = int((~truth & prediction).sum())
    tn = int((~truth & ~prediction).sum())
    fn = int((truth & ~prediction).sum())
    return dict(confusion_matrix=[[tn, fp], [fn, tp]],
                sand_precision=tp / (tp + fp) if tp + fp else None,
                sand_recall=tp / (tp + fn) if tp + fn else None)


def score(rows, labels, verified):
    status = dict(status="pending", threshold=None, baseline=None, candidate=None)
    label_map = {row["sample_id"]: row["reference_label"].strip() for row in labels}
    if len(label_map) != len(labels) or set(label_map) != {row["sample_id"] for row in rows}:
        raise ValueError("Reference IDs do not match the spatial split")
    if set(label_map.values()) - {"", "sand", "non_sand", "uncertain"}:
        raise ValueError("Unknown reference label")
    splits = {}
    status["counts"] = {}
    for role in ("calibration", "held_out"):
        group = [row for row in rows if row["role"] == role]
        status["counts"][role] = {
            "sand": sum(label_map[r["sample_id"]] == "sand" for r in group),
            "non_sand": sum(label_map[r["sample_id"]] == "non_sand" for r in group),
            "uncertain": sum(label_map[r["sample_id"]] == "uncertain" for r in group),
            "blank": sum(not label_map[r["sample_id"]] for r in group),
            "invalid_predictor": sum(not r["valid"] for r in group),
        }
        splits[role] = [r for r in group if r["valid"] and label_map[r["sample_id"]] in {"sand", "non_sand"}]
        status["counts"][role]["scorable"] = len(splits[role])
    if not verified or any(set(label_map[r["sample_id"]] for r in subset) != {"sand", "non_sand"}
                           for subset in splits.values()):
        status["reason"] = "Reference date, clarity and registration need verification and both splits need both scorable classes"
        return status

    def arrays(role):
        subset = splits[role]
        return (np.array([label_map[r["sample_id"]] == "sand" for r in subset]),
                np.array([r["baseline"] for r in subset]), np.array([r["ndsi"] for r in subset]))

    truth, base, index = arrays("calibration")
    def balanced_accuracy(threshold):
        prediction = base & (index >= threshold)
        return (prediction[truth].mean() + (~prediction[~truth]).mean()) / 2

    threshold = max(THRESHOLDS, key=lambda t: (balanced_accuracy(t), -t))
    truth, base, index = arrays("held_out")
    status.update(status="single_date_spot_check", threshold=float(threshold),
                  matrix_order=["non_sand", "sand"], baseline=metrics(truth, base),
                  candidate=metrics(truth, base & (index >= threshold)),
                  held_out_scored_class_counts={"sand": int(truth.sum()), "non_sand": int((~truth).sum())})
    return status


def prepare(package):
    source = package / "2022_blind_reference_sample.geojson"
    raw = json.loads(source.read_text())
    points = gpd.GeoDataFrame.from_features(raw["features"], crs="EPSG:4326").to_crs(32639)
    with np.load(package / "q1_exploratory_ndsi.npz", allow_pickle=False) as q1:
        transform = Affine(*q1["transform"])
        assert str(q1["crs"]) == "EPSG:32639"
    with np.load(package / "2022_scene_arrays.npz", allow_pickle=False) as scene:
        valid = scene["valid"].copy()
        baseline = scene["preliminary"].copy()
        index = scene["ndsi"].copy()
        ndvi = scene["ndvi"].copy()
    assert valid.sum() == 3974 and (valid & baseline).sum() == 3897
    assert not (baseline & (~valid | (ndvi > 0.20))).any()
    buffer = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m")
    polygon = buffer.set_index("segment_id").loc["ahsa_salwa-s0001"].geometry
    assert buffer.crs.to_epsg() == 32639 and points.geometry.map(polygon.covers).all()
    coords = np.column_stack((points.geometry.x, points.geometry.y))
    distances = np.linalg.norm(coords[:, None, :] - coords[None, :, :], axis=2)
    assert len(points) == points.sample_id.nunique() == 48 and np.min(distances[np.triu_indices(48, 1)]) >= 29.99
    # Block assignment is based on location only. Use the two northern zones
    # for calibration and their southern neighbors exclusively for holdout.
    north = set(points.groupby("zone").geometry.apply(lambda g: g.y.mean()).nlargest(2).index)
    rows, features = [], []
    for f, point in zip(raw["features"], points.itertuples(), strict=True):
        r, c = rowcol(transform, point.geometry.x, point.geometry.y)
        assert Point(*xy(transform, r, c)).distance(point.geometry) < 0.05
        rows.append(dict(sample_id=point.sample_id, zone=int(point.zone), row=int(r), column=int(c),
                         role="calibration" if point.zone in north else "held_out"))
        features.append(dict(f, properties={"sample_id": point.sample_id}))
    private = OUT / "analysis_only"
    blind = OUT / "reviewer"
    write_csv(private / "spatial_split.csv", rows, list(rows[0]))
    write_json(blind / "points.geojson", dict(type="FeatureCollection", features=features))
    template = blind / "reference_labels.csv"
    if not template.exists():
        labels = [dict(sample_id=f["properties"]["sample_id"],
                       longitude=f["geometry"]["coordinates"][0], latitude=f["geometry"]["coordinates"][1],
                       reference_label="", reference_date="", source_release="", notes="") for f in features]
        write_csv(template, labels, list(labels[0]))
    for row in rows:
        r, c = row["row"], row["column"]
        row.update(valid=bool(valid[r, c] and np.isfinite(index[r, c])),
                   baseline=bool(baseline[r, c]), ndsi=float(index[r, c]))
    write_json(private / "provenance.json", {
        "scene_arrays_sha256": sha256(package / "2022_scene_arrays.npz"),
        "source_points_sha256": sha256(source), "minimum_sample_spacing_m": float(
            np.min(distances[np.triu_indices(48, 1)])),
        "min_cross_split_spacing_m": min(float(distances[i, j]) for i, row in enumerate(rows)
                                        for j, other in enumerate(rows) if row["role"] != other["role"]),
        "calibration_zones": sorted(int(z) for z in north)})
    return rows, template


def self_test():
    rows, labels = [], []
    for role in ("calibration", "held_out"):
        for i, (label, index) in enumerate((("sand", 0.2), ("non_sand", -0.15), ("uncertain", 0.1))):
            key = f"{role}{i}"
            rows.append(dict(sample_id=key, role=role, valid=True, baseline=True, ndsi=index))
            labels.append(dict(sample_id=key, reference_label=label))
    result = score(rows, labels, True)
    assert result["baseline"]["confusion_matrix"] == [[0, 1], [0, 1]]
    assert result["candidate"]["confusion_matrix"] == [[1, 0], [0, 1]]
    assert result["counts"]["held_out"]["uncertain"] == 1
    labels[3]["reference_label"] = "non_sand"
    assert score(rows, labels, True)["candidate"] is None
    assert score(rows, labels, False)["threshold"] is None
    print("Synthetic split, scoring and abstention checks passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path, nargs="?")
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--reference-verified", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    if args.package:
        rows, template = prepare(args.package)
        original = read_csv(args.package / "2022_blind_reference_sample.csv")
        assert {r["sample_id"]: (r["longitude"], r["latitude"]) for r in original}.keys() == {
            r["sample_id"]: None for r in rows}.keys()
        labels = read_csv(args.labels or template)
        if args.reference_verified and any(r["reference_label"] and (
                r["reference_date"] != "2022-08-26" or not r["source_release"]) for r in labels):
            raise ValueError("Each reference label must identify the verified date and release")
        write_json(OUT / "analysis_only/comparison.json", score(rows, labels, args.reference_verified))


if __name__ == "__main__":
    main()
