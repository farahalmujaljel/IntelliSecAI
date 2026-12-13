"""Context chips (3x3 km, 10 m true colour) for a seeded random sample of segments, clearest 2023 Q3 scene."""
import json, pickle, random, collections, sys
import numpy as np, rasterio
from rasterio.windows import from_bounds
from shapely.geometry import shape, box
from concurrent.futures import ThreadPoolExecutor
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from pass1_scl import ENV, SEG, BUF_UTM, to_crs, ITEMS
from pyproj import Transformer
ITEM={i["id"]:i for l in ITEMS.values() for i in l}
P=pickle.load(open("pass1.pkl","rb"))
best=collections.defaultdict(lambda:(-1,None))
for seg,iid,dt,cc,epsg,cnt in P["records"]:
    if not (dt[:4]=="2023" and dt[5:7] in ("07","08","09")): continue
    n=cnt.sum(); v=cnt[[4,5,6,7]].sum()/n if n else 0
    if (v,-(cc or 0))>(best[seg][0],0): best[seg]=(v,iid)
N=int(sys.argv[1]) if len(sys.argv)>1 else 12
rng=random.Random(20271210); sample=[]
for cid in ["ahsa_salwa","ahsa_riyadh","abqaiq_salasil","batha_haradh"]:
    segs=[k for k in SEG if SEG[k]["corridor_id"]==cid]
    # systematic sample along chainage with random start -> even spatial spread
    step=len(segs)/N; start=rng.random()*step
    sample+= [segs[int(start+i*step)] for i in range(N)]
def chip(k):
    it=ITEM[best[k][1]]
    with rasterio.Env(**ENV):
        out=[]
        for b in ["red","green","blue"]:
            with rasterio.open(it["assets"][b]["href"]) as s:
                g=to_crs(BUF_UTM[k],s.crs.to_epsg()); c=g.centroid
                w=from_bounds(c.x-1500,c.y-1500,c.x+1500,c.y+1500,transform=s.transform)
                a=s.read(1,window=w,out_shape=(300,300),boundless=True,fill_value=0).astype(float)
                rb=it["assets"][b]["raster:bands"][0]; out.append(a*rb["scale"]+rb["offset"])
                tr=s.window_transform(w)
    rgb=np.clip(np.dstack(out)/0.5,0,1)
    return k,rgb,g,tr,it["id"]
with ThreadPoolExecutor(16) as ex: res=list(ex.map(chip,sample))
pickle.dump([(k,rgb,iid) for k,rgb,g,tr,iid in res],open("ctx_chips.pkl","wb"))
for cid in ["ahsa_salwa","ahsa_riyadh","abqaiq_salasil","batha_haradh"]:
    rr=[r for r in res if r[0].startswith(cid)]
    fig,axs=plt.subplots(3,4,figsize=(16,12.5))
    for ax,(k,rgb,g,tr,iid) in zip(axs.ravel(),rr):
        ax.imshow(rgb,extent=(tr.c,tr.c+3000,tr.f-3000,tr.f))
        x,y=g.exterior.xy; ax.plot(x,y,color="cyan",lw=1.2)
        ax.set_title(f"{k}  ({iid.split('_')[2][:8]})",fontsize=9); ax.set_xticks([]); ax.set_yticks([])
    fig.suptitle(f"{cid}: 3x3 km true colour, clearest 2023 Q3 scene; cyan = 200 m buffer",fontsize=12)
    fig.tight_layout(); fig.savefig(f"qa_{cid}.png",dpi=70); plt.close(fig)
print("ok",len(res))
