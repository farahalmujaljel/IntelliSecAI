import json, requests, time, sys
from shapely.geometry import shape, mapping, LineString, MultiLineString
from shapely.ops import unary_union, transform
from pyproj import Transformer
S="https://earth-search.aws.element84.com/v1/search"
G=json.load(open("geometry.json"))
inv = Transformer.from_crs(32639, 4326, always_xy=True).transform
def corridor_geom(cid):
    return LineString(G["corridors"][cid]["centerline_lonlat"]).simplify(0.0005)
def search(geom, dt, coll="sentinel-2-c1-l2a"):
    feats=[]; body={"collections":[coll],"intersects":mapping(geom),"datetime":dt,"limit":200,
         "fields":{"include":["id","properties.datetime","properties.eo:cloud_cover","properties.s2:mgrs_tile","properties.grid:code","properties.s2:processing_baseline","properties.s2:nodata_pixel_percentage","assets.red.href","assets.green.href","assets.blue.href","assets.nir.href","assets.swir16.href","assets.swir22.href","assets.scl.href","geometry"],"exclude":[]}}
    url=S
    while True:
        for a in range(5):
            try:
                r=requests.post(url,json=body,timeout=120); r.raise_for_status(); d=r.json(); break
            except Exception as e:
                time.sleep(3*(a+1))
        else: raise RuntimeError("stac failed")
        feats+=d["features"]
        nxt=[l for l in d.get("links",[]) if l.get("rel")=="next"]
        if not nxt: break
        body=nxt[0].get("body",body); url=nxt[0]["href"]
    return feats
if __name__=="__main__":
    out={}
    for cid in G["corridors"]:
        g=corridor_geom(cid); allf=[]
        for y in range(2021,2026):
            t=time.time(); f=search(g,f"{y}-01-01T00:00:00Z/{y}-12-31T23:59:59Z"); allf+=f
            print(cid,y,len(f),round(time.time()-t,1),flush=True)
        out[cid]=allf
    json.dump(out,open("stac_items.json","w"))
