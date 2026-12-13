"""Rebuild the repo's segment/buffer geometry (src/mheel/geometry.py rules) from the local KMZs."""
import json, zipfile, xml.etree.ElementTree as ET, sys
from pathlib import Path
from shapely.geometry import LineString, Polygon, mapping
from shapely.ops import substring, transform
from pyproj import Transformer
import hashlib

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC = REPO_ROOT / "data" / "raw" / "roads"
FILES = {"ahsa_salwa": "Al_Ahsa_Salwa_Route3_2km_Study_Area.kmz",
         "ahsa_riyadh": "Al_Ahsa_Riyadh_Route5_2km_Study_Area.kmz",
         "abqaiq_salasil": "Abqaiq_Salasil_Route4_2km_Study_Area.kmz",
         "batha_haradh": "Haradh_Al_Batha_GeoJSON_2km_Study_Area.kmz"}
fwd = Transformer.from_crs(4326, 32639, always_xy=True).transform
inv = Transformer.from_crs(32639, 4326, always_xy=True).transform
loc = lambda t: t.rsplit("}", 1)[-1]
out = {"segments": [], "corridors": {}}
for cid, name in FILES.items():
    p = SRC / name
    if not p.exists():
        raise FileNotFoundError(f"Missing road source: {p}")
    raw = p.read_bytes(); sha = hashlib.sha256(raw).hexdigest()
    with zipfile.ZipFile(p) as z:
        kml = [n for n in z.namelist() if n.lower().endswith(".kml")][0]
        root = ET.fromstring(z.read(kml))
    lines, polys = [], []
    for pm in (e for e in root.iter() if loc(e.tag) == "Placemark"):
        for e in pm.iter():
            if loc(e.tag) in ("LineString", "Polygon"):
                c = next(x for x in e.iter() if loc(x.tag) == "coordinates")
                pts = [tuple(map(float, t.split(",")[:2])) for t in c.text.split()]
                (lines if loc(e.tag) == "LineString" else polys).append(pts)
    assert len(lines) == 1, (cid, len(lines))
    line = transform(fwd, LineString(lines[0]))
    L = line.length; s = 0.0; k = 1
    while s < L:
        e = min(s + 1000.0, L); g = substring(line, s, e)
        buf = g.buffer(200.0, cap_style="flat")
        out["segments"].append({"corridor_id": cid, "segment_id": f"{cid}-s{k:04d}", "seq": k,
            "chainage_start_m": s, "chainage_end_m": e, "length_m": g.length,
            "buffer_utm": mapping(buf), "line_utm": mapping(g),
            "mid_lonlat": inv(*g.interpolate(0.5, normalized=True).coords[0])})
        s = e; k += 1
    out["corridors"][cid] = {"file": str(p), "sha256": sha, "length_km": L / 1000, "segments": k - 1,
                             "centerline_lonlat": lines[0], "study_area_lonlat": polys[0] if polys else None}
json.dump(out, open("geometry.json", "w"))
for c, v in out["corridors"].items(): print(c, v["segments"], round(v["length_km"], 1), v["sha256"][:12], v["file"])
print("total", len(out["segments"]))
