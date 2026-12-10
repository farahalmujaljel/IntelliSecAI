from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import geopandas as gpd
from shapely.geometry import LineString, Polygon
from shapely.ops import substring

from .io import sha256, write_csv, write_json

WGS84 = "EPSG:4326"
PROJECTED_CRS = "EPSG:32639"  # UTM zone 39N covers all four eastern Saudi corridors.


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _coordinates(text: str | None) -> list[tuple[float, float]]:
    if not text:
        return []
    output = []
    for token in text.split():
        parts = token.split(",")
        output.append((float(parts[0]), float(parts[1])))
    return output


def read_kmz(path: Path, corridor_id: str, drive_file_id: str) -> list[dict[str, Any]]:
    features: list[dict[str, Any]] = []
    with ZipFile(path) as archive:
        members = [name for name in archive.namelist() if name.lower().endswith(".kml")]
        if not members:
            raise ValueError(f"{path} contains no KML member")
        for member in members:
            root = ET.fromstring(archive.read(member))
            for index, placemark in enumerate((e for e in root.iter() if _local(e.tag) == "Placemark"), 1):
                direct = {_local(child.tag): child for child in placemark}
                properties: dict[str, Any] = {
                    "corridor_id": corridor_id,
                    "source_key": f"{drive_file_id}:{member}:placemark-{index}",
                    "source_file": path.name,
                    "drive_file_id": drive_file_id,
                    "kml_member": member,
                    "source_name": direct.get("name").text if direct.get("name") is not None else None,
                    "source_description": direct.get("description").text if direct.get("description") is not None else None,
                    "source_style_url": direct.get("styleUrl").text if direct.get("styleUrl") is not None else None,
                }
                for element in placemark.iter():
                    kind = _local(element.tag)
                    if kind in {"Data", "SimpleData"} and element.attrib.get("name"):
                        value = element.text
                        value_node = next((c for c in element if _local(c.tag) == "value"), None)
                        properties[f"source_attr__{element.attrib['name']}"] = value_node.text if value_node is not None else value
                line = next((e for e in placemark.iter() if _local(e.tag) == "LineString"), None)
                polygon = next((e for e in placemark.iter() if _local(e.tag) == "Polygon"), None)
                if line is not None:
                    node = next((e for e in line.iter() if _local(e.tag) == "coordinates"), None)
                    geometry = LineString(_coordinates(node.text if node is not None else None))
                    geometry_role = "centerline"
                elif polygon is not None:
                    node = next((e for e in polygon.iter() if _local(e.tag) == "coordinates"), None)
                    geometry = Polygon(_coordinates(node.text if node is not None else None))
                    geometry_role = "source_study_area"
                else:
                    continue
                properties.update({"geometry_role": geometry_role, "geometry": geometry})
                features.append(properties)
    return features


def import_roads(config: dict[str, Any], root: Path) -> dict[str, Any]:
    roads = config["sources"]["roads"]
    all_features: list[dict[str, Any]] = []
    provenance = []
    for corridor_id, source in roads.items():
        path = root / config["paths"]["roads"] / source["filename"]
        if not path.exists():
            raise FileNotFoundError(f"missing approved road file: {path}")
        all_features.extend(read_kmz(path, corridor_id, source["file_id"]))
        provenance.append({"corridor_id": corridor_id, "drive_file_id": source["file_id"], "filename": source["filename"], "sha256": sha256(path), "bytes": path.stat().st_size})

    raw = gpd.GeoDataFrame(all_features, geometry="geometry", crs=WGS84)
    centerlines = raw[raw.geometry_role == "centerline"].copy()
    source_areas = raw[raw.geometry_role == "source_study_area"].copy()
    if set(centerlines.corridor_id) != set(roads):
        raise ValueError("every configured corridor must have exactly one recoverable centerline")
    if centerlines.corridor_id.duplicated().any():
        raise ValueError("multiple centerlines for a corridor require an explicit part decision")
    projected = centerlines.to_crs(PROJECTED_CRS)
    segment_rows = []
    length_target = float(config["geometry"]["segment_length_m"])
    for _, row in projected.iterrows():
        length = row.geometry.length
        start = 0.0
        sequence = 1
        while start < length:
            end = min(start + length_target, length)
            geometry = substring(row.geometry, start, end)
            segment_rows.append({
                "corridor_id": row.corridor_id,
                "segment_id": f"{row.corridor_id}-s{sequence:04d}",
                "parent_source_key": row.source_key,
                "segment_sequence": sequence,
                "chainage_start_m": start,
                "chainage_end_m": end,
                "length_m": geometry.length,
                "derived": True,
                "geometry": geometry,
            })
            start = end
            sequence += 1
    segments = gpd.GeoDataFrame(segment_rows, geometry="geometry", crs=PROJECTED_CRS)
    buffers = segments.drop(columns="geometry").copy()
    buffers = gpd.GeoDataFrame(buffers, geometry=segments.geometry.buffer(float(config["geometry"]["buffer_each_side_m"]), cap_style="flat"), crs=PROJECTED_CRS)
    points = segments.drop(columns="geometry").copy()
    points = gpd.GeoDataFrame(points, geometry=segments.geometry.interpolate(0.5, normalized=True), crs=PROJECTED_CRS).to_crs(WGS84)
    points["requested_longitude"] = points.geometry.x
    points["requested_latitude"] = points.geometry.y

    processed = root / "data/processed"
    processed.mkdir(parents=True, exist_ok=True)
    gpkg = processed / "geometry.gpkg"
    if gpkg.exists():
        gpkg.unlink()
    centerlines.to_file(gpkg, layer="source_centerlines", driver="GPKG")
    source_areas.to_file(gpkg, layer="source_study_areas", driver="GPKG", mode="a")
    segments.to_file(gpkg, layer="segments_1km", driver="GPKG", mode="a")
    buffers.to_file(gpkg, layer="buffers_200m", driver="GPKG", mode="a")
    points.to_file(gpkg, layer="weather_request_points", driver="GPKG", mode="a")

    fields = sorted({key for feature in all_features for key in feature if key != "geometry"})
    crosswalk = [{"source_field": field.removeprefix("source_attr__"), "normalized_field": field, "transformation": "preserved text" if field.startswith("source_attr__") else "pipeline metadata"} for field in fields]
    write_csv(processed / "road_attribute_crosswalk.csv", crosswalk, ["source_field", "normalized_field", "transformation"])
    write_json(processed / "road_source_provenance.json", {"drive_folder_id": config["sources"]["roads_drive_folder_id"], "files": provenance})
    qa = {
        "status": "real_source_import_verified",
        "source_feature_count": len(raw), "source_centerline_count": len(centerlines),
        "source_study_area_count": len(source_areas), "derived_segment_count": len(segments),
        "derived_buffer_count": len(buffers), "projected_crs": PROJECTED_CRS,
        "segment_length_target_m": length_target, "buffer_each_side_m": config["geometry"]["buffer_each_side_m"],
        "valid_source_geometries": bool(raw.geometry.is_valid.all()),
        "valid_derived_geometries": bool(segments.geometry.is_valid.all() and buffers.geometry.is_valid.all()),
        "corridors": {corridor: int((segments.corridor_id == corridor).sum()) for corridor in roads},
        "terminal_segments_short": int((segments.length_m < length_target - 1).sum()),
        "source_2km_polygons_reused_as_provenance_only": True,
    }
    write_json(root / config["paths"]["outputs"] / "qa" / "geometry.json", qa)
    return qa

