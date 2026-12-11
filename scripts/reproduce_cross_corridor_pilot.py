"""Reproduce the archived diagnostic without editing the supplied archive."""
import argparse
import csv
from datetime import date
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import geopandas as gpd
from shapely.geometry import Point, shape

from mheel.io import sha256, write_csv, write_json


OUT = Path("outputs/review/sand_mapping_cross_corridor_followup")
DATES = {"ahsa_salwa-s0050": ("2021-11-17", "2021-11-15"),
         "batha_haradh-s0150": ("2024-09-24", "2024-09-25")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    buffers = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m").to_crs(4326)
    official = buffers.set_index("segment_id")
    with ZipFile(args.archive) as archive, TemporaryDirectory(prefix="mheel-replay-") as tmp:
        directory = Path(tmp)
        names = ["score_pilot.py", "pilot_result.json", "reviewed_labels_and_predictions.csv"]
        names += [f"{site}_{suffix}.json" for site in DATES for suffix in ("data", "geom", "reference")]
        for name in names:
            archive.extract(name, directory)
        expected = json.loads(archive.read("pilot_result.json"))
        run = subprocess.run([sys.executable, "-I", str(directory / "score_pilot.py")],
                             cwd=directory, check=True, capture_output=True, text=True, timeout=30)
        actual = json.loads((directory / "pilot_result.json").read_text())
        assert actual == expected
        rows = list(csv.DictReader(io.StringIO((directory / "reviewed_labels_and_predictions.csv").read_text())))
        assert rows == list(csv.DictReader(io.StringIO(archive.read("reviewed_labels_and_predictions.csv").decode())))
        assert len(rows) == len({r["sample_id"] for r in rows}) == 60
        evidence = {}
        for site, (reference_date, sentinel_date) in DATES.items():
            data = json.loads(archive.read(f"{site}_data.json"))
            archived = json.loads(archive.read(f"{site}_geom.json"))["features"][0]
            reference = json.loads(archive.read(f"{site}_reference.json"))
            assert archived["properties"]["segment_id"] == data["segment"] == site
            assert date.fromisoformat(sentinel_date).strftime("%Y%m%d") in data["source"]
            expected_date = int(reference_date.replace("-", ""))
            assert expected_date in {r["SRC_DATE"] for r in data["reference_sources"]}
            assert expected_date in {f["attributes"]["SRC_DATE"] for f in reference["data"]["features"]}
            points = [Point(float(r["lon"]), float(r["lat"])) for r in rows if r["segment_id"] == site]
            assert len(points) == 30 and all(official.loc[site].geometry.covers(p)
                                            and shape(archived["geometry"]).covers(p) for p in points)
            quarter = f"{sentinel_date[:4]}Q{(int(sentinel_date[5:7])-1)//3+1}"
            inventory = Path("outputs/satellite/archive_inventory") / site.rsplit("-", 1)[0] / f"{quarter}.json"
            catalogue = json.loads(inventory.read_text())["scenes"]
            exact = any(r["scene_id"] == data["source"].removesuffix(".SAFE") and site in r["segment_ids"]
                        for r in catalogue)
            evidence[site] = dict(reference_date=reference_date, sentinel_date=sentinel_date,
                                  exact_sentinel_product=data["source"], exact_project_inventory_match=exact,
                                  points_in_both_buffers=len(points), tiles_with_recorded_hash=len(data["tiles"]),
                                  pixel_address_verification="Not independently possible: archive omits row, column, affine and raw pixels",
                                  original_reference_pixels_available=False)
        actual["verification"] = dict(archive_sha256=sha256(args.archive), exact_scoring_and_csv_match=True,
                                      sites=evidence, prior_holdout_excluded="batha_haradh-s0150")
        write_json(OUT / "frozen_replay.json", actual)
        write_csv(OUT / "reproduced_labels.csv", rows, list(rows[0]))
        print(run.stdout)


if __name__ == "__main__":
    main()
