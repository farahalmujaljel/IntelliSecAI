"""Pass 2: spectral sand screening on up to 3 clearest scenes per segment-quarter (selected from pass 1 SCL counts)."""
import json, pickle, time, collections
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np, rasterio
from rasterio.windows import from_bounds, Window, bounds as wbounds
from rasterio.features import geometry_mask
from rasterio.enums import Resampling
from pass1_scl import ENV as _E, SEG, BUF_UTM, to_crs, ITEMS
VALID=[4,5,6,7]
ENV=dict(_E); ENV['GDAL_CACHEMAX']=3072
ITEM={i["id"]:(c,i) for c,l in ITEMS.items() for i in l}
def quarter(dt): return f"{dt[:4]}Q{(int(dt[5:7])-1)//3+1}"
def select(records, k=3, min_frac=0.5):
    best=collections.defaultdict(dict)  # (seg,q) -> date -> record with most inside pixels
    for r in records:
        seg,iid,dt,cc,epsg,cnt=r
        n=cnt.sum();
        if n==0: continue
        v=cnt[VALID].sum()/n
        key=(seg,quarter(dt)); day=dt[:10]
        cur=best[key].get(day)
        if cur is None or v>cur[0]: best[key][day]=(v,iid,dt)
    chosen=collections.defaultdict(list)
    for key,days in best.items():
        top=sorted(days.values(),reverse=True)[:k]
        for v,iid,dt in top:
            if v>=min_frac: chosen[iid].append(key[0])
    return chosen
def scale(asset):
    rb=(asset.get("raster:bands") or [{}])[0]; return rb.get("scale",1e-4), rb.get("offset",0.0)
BANDS=["blue","green","red","nir","swir16","swir22"]
def process(iid, segs, chips):
    cid,it=ITEM[iid]; out=[]; chip_out={}
    with rasterio.Env(**ENV):
        srcs={b:rasterio.open(it["assets"][b]["href"]) for b in BANDS+["scl"]}
        try:
            ref=srcs["swir16"]; epsg=ref.crs.to_epsg()
            for k in segs:
                g=to_crs(BUF_UTM[k],epsg)
                w=from_bounds(*g.bounds,transform=ref.transform).round_offsets().round_lengths()
                w=Window(w.col_off,w.row_off,w.width+1,w.height+1)
                bb=wbounds(w,ref.transform); shp=(int(w.height),int(w.width))
                arr={}
                for b in BANDS+["scl"]:
                    s=srcs[b]; ww=from_bounds(*bb,transform=s.transform)
                    a=s.read(1,window=ww,out_shape=shp,boundless=True,fill_value=0,resampling=Resampling.nearest)
                    if b=="scl": arr[b]=a
                    else:
                        sc,of=scale(it["assets"][b]); arr[b]=np.where(a==0,np.nan,a*sc+of)
                inside=geometry_mask([g],out_shape=shp,transform=ref.window_transform(w),invert=True)
                valid=inside&np.isin(arr["scl"],VALID)&np.isfinite(arr["red"])&np.isfinite(arr["swir22"])
                R,N,S1,S2,B,Gr=arr["red"],arr["nir"],arr["swir16"],arr["swir22"],arr["blue"],arr["green"]
                with np.errstate(all="ignore"):
                    ndvi=(N-R)/(N+R); bright=(R+N+S1)/3; ratio=S1/S2; red_idx=R/B
                    bsi=((S1+R)-(N+B))/((S1+R)+(N+B))
                repo=valid&(ndvi<=0.2)&(bright>=0.12)&(S1>=0.08)
                veg=valid&(ndvi>0.2)
                evap=repo&(ratio>1.15)
                strict=repo&(ndvi<=0.15)&(ratio<=1.15)
                dark=valid&~veg&(bright<0.12)
                water=valid&(arr["scl"]==6)
                grid={}
                for bmin in (0.10,0.12,0.15,0.20,0.25):
                    for nmax in (0.10,0.15,0.20):
                        base=valid&(ndvi<=nmax)&(bright>=bmin)&(S1>=0.08)
                        for rmax in (1.10,1.15,1.20,99):
                            grid[f"{bmin}_{nmax}_{rmax}"]=int((base&(ratio<=rmax)).sum())
                bsi_pos=int((valid&(bsi>0)&(ndvi<=0.2)).sum())
                def med(x,m): return float(np.nanmedian(x[m])) if m.any() else np.nan
                out.append(dict(segment_id=k,item=iid,datetime=it["properties"]["datetime"],quarter=quarter(it["properties"]["datetime"]),
                    n_inside=int(inside.sum()),n_valid=int(valid.sum()),n_repo=int(repo.sum()),n_strict=int(strict.sum()),
                    n_veg=int(veg.sum()),n_evap=int(evap.sum()),n_dark=int(dark.sum()),n_water=int(water.sum()),
                    med_bright_valid=med(bright,valid),med_ratio_valid=med(ratio,valid),med_redidx_valid=med(red_idx,valid),
                    med_redidx_strict=med(red_idx,strict),med_bsi_valid=med(bsi,valid),grid=grid,n_bsi_pos=bsi_pos,mean_ndvi_valid=med(ndvi,valid)))
                if (k,iid) in chips:
                    rgb=np.dstack([R,Gr,B]); chip_out[k]=dict(rgb=np.clip(rgb/0.45*255,0,255).astype(np.uint8),
                        inside=inside,strict=strict,repo=repo,veg=veg,evap=evap,valid=valid,item=iid)
        finally:
            for s in srcs.values(): s.close()
    return out, chip_out
if __name__=="__main__":
    P=pickle.load(open("pass1.pkl","rb"))
    chosen=select(P["records"])
    top={(seg,i) for i,v in chosen.items() for seg in v}
    # chip: for each segment, the clearest scene in 2023Q3 (or best available) for visual QA
    chips=set()
    bestq=collections.defaultdict(lambda:(-1,None))
    for seg,iid,dt,cc,epsg,cnt in P["records"]:
        if not dt.startswith("2023-0") or dt[5:7] not in ("07","08","09"): continue
        n=cnt.sum(); v=cnt[VALID].sum()/n if n else 0
        if v>bestq[seg][0]: bestq[seg]=(v,iid)
    for seg,(v,iid) in bestq.items():
        if iid: chips.add((seg,iid)); chosen.setdefault(iid,[]);
        if iid and seg not in chosen[iid]: chosen[iid].append(seg)
    print("items",len(chosen),"segment-scene pairs",sum(len(v) for v in chosen.values()),flush=True)
    res=[]; allchips={}; fails=[]; t0=time.time()
    with ThreadPoolExecutor(12) as ex:
        futs={ex.submit(process,i,s,chips):i for i,s in chosen.items()}
        for n,f in enumerate(as_completed(futs),1):
            try: r,c=f.result(); res+=r; allchips.update(c)
            except Exception as e: fails.append((futs[f],repr(e)[:200]))
            if n%25==0: print(n,len(res),len(fails),round(time.time()-t0),flush=True)
    pickle.dump({"rows":res,"fails":fails,"top":top},open("pass2.pkl","wb"))
    pickle.dump(allchips,open("chips.pkl","wb"))
    print("done",len(res),"fails",len(fails),round(time.time()-t0))
