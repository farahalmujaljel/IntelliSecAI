"""Verify reference-date polygons around a small visually selected blind sample."""
from concurrent.futures import ThreadPoolExecutor
import json
from math import pi

from affine import Affine
import geopandas as gpd
from pyproj import Transformer
import requests
from shapely.geometry import Point, Polygon, box, mapping

from mheel.io import write_csv, write_json
from reproduce_cross_corridor_pilot import OUT


PIXELS = {
    "batha_haradh-s0154": [(70, 65), (165, 130), (85, 222), (173, 222)],
    "ahsa_riyadh-s0150": [(70, 75), (156, 131), (194, 215), (120, 244)],
}


def main():
    buffers = gpd.read_file("data/processed/geometry.gpkg", layer="buffers_200m").set_index("segment_id")
    to_utm = Transformer.from_crs(3857, buffers.crs, always_xy=True)
    to_deg = Transformer.from_crs(buffers.crs, 4326, always_xy=True)
    inventory = json.loads((OUT / "reference_screen.json").read_text())

    def prepare(site):
        record = next(r for r in inventory if r["segment"] == site)
        match, = record["nearest_catalogue_matches"]
        tile_z, tile_y, tile_x = map(int, record["tile_url"].rsplit("/", 3)[-3:])
        edge = pi * 6378137
        step = 2 * edge / (256 * 2**tile_z)
        tile = Affine(step, 0, -edge + tile_x * 256 * step, 0, -step, edge - tile_y * 256 * step)
        # The centers are reference-screening locations, not claims about the
        # as-yet-unread Sentinel source grid. Use a 10 m square with 5 m margin.
        candidates = []
        for x, y in PIXELS[site]:
            e, n = to_utm.transform(*(tile * (x + .5, y + .5)))
            footprint = box(e - 10, n - 10, e + 10, n + 10)
            if not buffers.loc[site].geometry.covers(footprint):
                continue
            corners = [to_deg.transform(*p) for p in footprint.exterior.coords]
            lon, lat = to_deg.transform(e, n)
            candidates.append((Point(lon, lat), Polygon(corners)))
        if not candidates:
            return record, []
        coords = [p for _, poly in candidates for p in poly.exterior.coords]
        envelope = ",".join(str(value) for value in (
            min(p[0] for p in coords), min(p[1] for p in coords),
            max(p[0] for p in coords), max(p[1] for p in coords)))
        rows = []
        try:
            response = requests.get(
                "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/0/query",
                params=dict(f="json", geometry=envelope, geometryType="esriGeometryEnvelope",
                            spatialRel="esriSpatialRelIntersects", inSR=4326, outSR=4326,
                            outFields="OBJECTID,SRC_DATE,SRC_RES,SRC_ACC,SRC_DESC,MinMapLevel,MaxMapLevel",
                            returnGeometry="true"), timeout=15)
            response.raise_for_status()
            payload = response.json()
            record["footprint_metadata"] = payload
            dates = {}
            for feature in payload.get("features", []):
                attrs = feature["attributes"]
                if not attrs["MinMapLevel"] <= tile_z <= attrs["MaxMapLevel"]:
                    continue
                polygon = Polygon()
                for ring in feature.get("geometry", {}).get("rings", []):
                    polygon = polygon.symmetric_difference(Polygon(ring).buffer(0))
                day = attrs["SRC_DATE"]
                dates[day] = dates[day].union(polygon) if day in dates else polygon
            date_code = int(match["reference_point_date"].replace("-", ""))
            for point, footprint in candidates:
                if not (date_code in dates and dates[date_code].covers(footprint)
                        and not any(p.intersection(footprint).area for d, p in dates.items() if d != date_code)):
                    continue
                rows.append(dict(sample_id=f"{site}-B{len(rows)+1:02d}", segment_id=site,
                                 longitude=point.x, latitude=point.y,
                                 reference_date=match["reference_point_date"], reference_label="uncertain",
                                 non_sand_subtype="", notes="Reference screen only; check exact Sentinel grid and local registration"))
        except (requests.RequestException, ValueError) as exc:
            record["footprint_error"] = type(exc).__name__
        record["reference_footprints_verified"] = len(rows)
        record["uncertain"] = len(rows)
        record["labels_prepared"] = bool(rows)
        return record, rows

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(prepare, PIXELS))
    write_json(OUT / "footprint_reference_manifest.json", [r for r, _ in results])
    rows = [row for _, subset in results for row in subset]
    if rows:
        write_csv(OUT / "blind_reference_labels.csv", rows, list(rows[0]))
        write_json(OUT / "blind_reference_points.geojson", {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": mapping(Point(r["longitude"], r["latitude"])),
             "properties": {"sample_id": r["sample_id"], "reference_date": r["reference_date"]}} for r in rows]})
    print([(r["segment"], len(rows), r.get("footprint_error")) for r, rows in results])


if __name__ == "__main__":
    main()
