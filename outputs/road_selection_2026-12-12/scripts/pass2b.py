"""Pass 2b: spectral sand screening, one clearest scene per corridor-quarter-tile (20 m), plus a repeatability scene for 2023Q3/2024Q3."""
import pickle, time, collections, re
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np, rasterio
from rasterio.windows import from_bounds, Window, bounds as wbounds
from rasterio.features import geometry_mask
from rasterio.enums import Resampling
from pass1_scl import ENV as _E, SEG, BUF_UTM, to_crs, ITEMS
ENV=dict(_E); ENV.update(GDAL_CACHEMAX=1024,GDAL_HTTP_TIMEOUT=40,GDAL_HTTP_CONNECTTIMEOUT=15,GDAL_HTTP_MAX_RETRY=6,GDAL_HTTP_RETRY_DELAY=3,GDAL_HTTP_LOW_SPEED_TIME=30,GDAL_HTTP_LOW_SPEED_LIMIT=1000)
VALID=[4,5,6,7]
ITEM={i["id"]:(c,i) for c,l in ITEMS.items() for i in l}
def quarter(dt): return f"{dt[:4]}Q{(int(dt[5:7])-1)//3+1}"
def tile(iid): return re.search(r"_T?(\d\d[A-Z]{3})_",iid).group(1)
def plan(records):
    seginfo=collections.defaultdict(dict)   # (corridor,item) -> seg -> (valid, nodata)
    meta={}
    for seg,iid,dt,cc,epsg,cnt in records:
        n=cnt.sum()
        if n==0: continue
        c=SEG[seg]["corridor_id"]; seginfo[(c,iid)][seg]=(cnt[VALID].sum()/n, cnt[0]/n); meta[(c,iid)]=(quarter(dt),tile(iid))
    groups=collections.defaultdict(list)
    for (c,iid),(q,t) in meta.items():
        full=[v for v,nd in seginfo[(c,iid)].values() if nd<0.01]
        if full: groups[(c,q,t)].append((np.mean(full)>=0.98, len(full), np.mean(full), iid))
    chosen={}; rep={}
    for key,cands in groups.items():
        cands.sort(reverse=True); chosen[key]=cands[0][3]
        if key[1] in ("2023Q3","2024Q3") and len(cands)>1: rep[key]=cands[1][3]
    bycq=collections.defaultdict(list); byall=collections.defaultdict(list)
    for (c,q,t),iid in chosen.items(): bycq[(c,q)].append(iid)
    for (c,iid),(q,t) in meta.items(): byall[(c,q)].append(iid)
    assign=collections.defaultdict(set); roles={}
    for seg in SEG:
        c=SEG[seg]["corridor_id"]
        for q in [f"{y}Q{k}" for y in range(2021,2026) for k in range(1,5)]:
            opts=[(seginfo[(c,i)][seg][0],i) for i in bycq[(c,q)] if seg in seginfo[(c,i)]]
            best=max(opts) if opts else (0,None)
            if best[0]<0.9:
                own=[(seginfo[(c,i)][seg][0],i) for i in byall[(c,q)] if seg in seginfo[(c,i)]]
                if own: best=max(own)
            if best[1]: assign[best[1]].add(seg); roles[(seg,best[1])]="primary"
    for (c,q,t),iid in rep.items():
        for seg,(v,nd) in seginfo[(c,iid)].items():
            if nd<0.01 and v>=0.9 and (seg,iid) not in roles: assign[iid].add(seg); roles[(seg,iid)]="repeat"
    return {k:sorted(v) for k,v in assign.items()}, roles
BANDS=["red","nir","swir16","swir22","scl"]
def scale(a): rb=(a.get("raster:bands") or [{}])[0]; return rb.get("scale",1e-4), rb.get("offset",0.0)
def process(iid, segs):
    cid,it=ITEM[iid]; out=[]
    with rasterio.Env(**ENV):
        srcs={b:rasterio.open(it["assets"][b]["href"]) for b in BANDS}
        try:
            ref=srcs["swir16"]; epsg=ref.crs.to_epsg()
            for k in segs:
                g=to_crs(BUF_UTM[k],epsg)
                w=from_bounds(*g.bounds,transform=ref.transform).round_offsets().round_lengths()
                w=Window(w.col_off,w.row_off,w.width+1,w.height+1); bb=wbounds(w,ref.transform); shp=(int(w.height),int(w.width))
                arr={}
                for b in BANDS:
                    s=srcs[b]; a=s.read(1,window=from_bounds(*bb,transform=s.transform),out_shape=shp,boundless=True,fill_value=0,resampling=Resampling.nearest)
                    if b=="scl": arr[b]=a
                    else: sc,of=scale(it["assets"][b]); arr[b]=np.where(a==0,np.nan,a*sc+of)
                inside=geometry_mask([g],out_shape=shp,transform=ref.window_transform(w),invert=True)
                R,N,S1,S2=arr["red"],arr["nir"],arr["swir16"],arr["swir22"]
                valid=inside&np.isin(arr["scl"],VALID)&np.isfinite(R)&np.isfinite(N)&np.isfinite(S1)&np.isfinite(S2)
                with np.errstate(all="ignore"):
                    ndvi=(N-R)/(N+R); bright=(R+N+S1)/3; ratio=S1/S2
                grid={}
                for bmin in (0.10,0.12,0.15,0.20,0.25,0.30):
                    for nmax in (0.10,0.15,0.20):
                        base=valid&(ndvi<=nmax)&(bright>=bmin)&(S1>=0.08)
                        for rmax in (1.10,1.15,1.20,99):
                            grid[f"{bmin}_{nmax}_{rmax}"]=int((base&(ratio<=rmax)).sum())
                med=lambda x: float(np.nanmedian(x[valid])) if valid.any() else np.nan
                out.append(dict(segment_id=k,item=iid,datetime=it["properties"]["datetime"],quarter=quarter(it["properties"]["datetime"]),
                    n_inside=int(inside.sum()),n_valid=int(valid.sum()),n_veg=int((valid&(ndvi>0.2)).sum()),
                    n_dark=int((valid&(ndvi<=0.2)&(bright<0.12)).sum()),grid=grid,
                    med_bright=med(bright),med_ratio=med(ratio),med_ndvi=med(ndvi)))
        finally:
            for s in srcs.values(): s.close()
    return out
if __name__=="__main__":
    import os, hashlib
    P=pickle.load(open("pass1.pkl","rb")); assign,roles=plan(P["records"])
    pickle.dump(roles,open("roles.pkl","wb"))
    todo={i:s for i,s in assign.items() if not os.path.exists(f"shards/{i}.pkl")}
    print("items",len(assign),"todo",len(todo),flush=True)
    t0=time.time(); n=0
    with ThreadPoolExecutor(8) as ex:
        futs={ex.submit(process,i,s):i for i,s in todo.items()}
        for f in as_completed(futs):
            i=futs[f]; n+=1
            try:
                r=f.result(); pickle.dump(r,open(f"shards/{i}.pkl.tmp","wb")); os.replace(f"shards/{i}.pkl.tmp",f"shards/{i}.pkl")
            except Exception as e: print("FAIL",i,repr(e)[:150],flush=True)
            if n%20==0: print(n,len(todo),round(time.time()-t0),flush=True)
    print("done",round(time.time()-t0),flush=True)
