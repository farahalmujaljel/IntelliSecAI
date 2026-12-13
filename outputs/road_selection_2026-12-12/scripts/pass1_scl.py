"""Pass 1: per segment x scene SCL class counts inside the 200 m buffer, for every catalogued scene."""
import json, sys, time, pickle, threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np, rasterio
from rasterio.windows import from_bounds, Window
from rasterio.features import geometry_mask
from shapely.geometry import shape
from shapely.ops import transform as stransform
from pyproj import Transformer
ENV=dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",AWS_NO_SIGN_REQUEST="YES",GDAL_HTTP_MULTIRANGE="YES",
         GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",VSI_CACHE=True,GDAL_CACHEMAX=256,
         CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",GDAL_HTTP_MAX_RETRY=5,GDAL_HTTP_RETRY_DELAY=2)
G=json.load(open("geometry.json")); ITEMS=json.load(open("stac_items.json"))
SEG={s["segment_id"]:s for s in G["segments"]}
ll=Transformer.from_crs(32639,4326,always_xy=True).transform
BUF_UTM={k:shape(s["buffer_utm"]) for k,s in SEG.items()}
BUF_LL={k:stransform(ll,g) for k,g in BUF_UTM.items()}
_tr={}
def to_crs(g,epsg):
    if epsg==32639: return g
    if epsg not in _tr: _tr[epsg]=Transformer.from_crs(32639,epsg,always_xy=True).transform
    return stransform(_tr[epsg],g)
def process(cid,it):
    foot=shape(it["geometry"])
    segs=[k for k in SEG if SEG[k]["corridor_id"]==cid and foot.intersects(BUF_LL[k])]
    out=[]
    if not segs: return out
    with rasterio.Env(**ENV):
        with rasterio.open(it["assets"]["scl"]["href"]) as src:
            epsg=src.crs.to_epsg()
            for k in segs:
                g=to_crs(BUF_UTM[k],epsg)
                w=from_bounds(*g.bounds,transform=src.transform).round_offsets().round_lengths()
                w=Window(w.col_off,w.row_off,w.width+1,w.height+1)
                a=src.read(1,window=w,boundless=True,fill_value=0)
                inside=geometry_mask([g],out_shape=a.shape,transform=src.window_transform(w),invert=True)
                cnt=np.bincount(a[inside].ravel(),minlength=12)[:12]
                out.append((k,it["id"],it["properties"]["datetime"],it["properties"].get("eo:cloud_cover"),epsg,cnt.astype(np.int32),
                            # per-pixel arrays for persistence diagnostics (20 m grid of this tile window)
                            ))
    return out
if __name__=="__main__":
    tasks=[(cid,it) for cid,lst in ITEMS.items() for it in lst]
    print("tasks",len(tasks),flush=True)
    res=[]; t0=time.time(); fails=[]
    with ThreadPoolExecutor(24) as ex:
        futs={ex.submit(process,c,i):(c,i["id"]) for c,i in tasks}
        for n,f in enumerate(as_completed(futs),1):
            try: res.extend(f.result())
            except Exception as e: fails.append((futs[f],repr(e)[:200]))
            if n%250==0: print(n,len(res),len(fails),round(time.time()-t0),flush=True)
    pickle.dump({"records":res,"fails":fails},open("pass1.pkl","wb"))
    print("done",len(res),"fails",len(fails),round(time.time()-t0))
