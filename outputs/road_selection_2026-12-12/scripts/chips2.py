import json, pickle, random, collections, sys
import numpy as np, rasterio
from rasterio.windows import from_bounds
from concurrent.futures import ThreadPoolExecutor
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from pass1_scl import ENV, SEG, BUF_UTM, to_crs, ITEMS
ITEM={i["id"]:i for l in ITEMS.values() for i in l}
P=pickle.load(open("pass1.pkl","rb"))
REC=collections.defaultdict(list)
for seg,iid,dt,cc,epsg,cnt in P["records"]:
    n=cnt.sum(); REC[seg].append((cnt[[4,5,6,7]].sum()/n if n else 0, cnt[0]/n if n else 1, dt, iid))
def clearest(seg, months=("07","08","09"), year="2023"):
    c=[r for r in REC[seg] if r[2][:4]==year and r[2][5:7] in months and r[1]<0.01]
    return max(c)[3]
def chip(seg, iid, half=1250, px=250):
    it=ITEM[iid]; out=[]
    with rasterio.Env(**ENV):
        for b in ["red","green","blue"]:
            with rasterio.open(it["assets"][b]["href"]) as s:
                g=to_crs(BUF_UTM[seg],s.crs.to_epsg()); c=g.centroid
                w=from_bounds(c.x-half,c.y-half,c.x+half,c.y+half,transform=s.transform)
                a=s.read(1,window=w,out_shape=(px,px),boundless=True,fill_value=0).astype(float)
                rb=it["assets"][b]["raster:bands"][0]; out.append(a*rb["scale"]+rb["offset"]); tr=s.window_transform(w)
    return np.clip(np.dstack(out)/0.5,0,1), g, tr
def grid(items, fname, title, cols=8, half=1250):
    with ThreadPoolExecutor(16) as ex: res=list(ex.map(lambda t: chip(t[0],t[1],half), items))
    rows=(len(items)+cols-1)//cols
    fig,axs=plt.subplots(rows,cols,figsize=(cols*3,rows*3.25))
    for ax in np.ravel(axs): ax.axis("off")
    for ax,(t,(rgb,g,tr)) in zip(np.ravel(axs),zip(items,res)):
        ax.imshow(rgb,extent=(tr.c,tr.c+2*half,tr.f-2*half,tr.f)); x,y=g.exterior.xy; ax.plot(x,y,color="cyan",lw=1)
        ax.set_title(t[2],fontsize=9)
    fig.suptitle(title,fontsize=13); fig.tight_layout(); fig.savefig(fname,dpi=55); plt.close(fig)
if __name__=="__main__":
    rng=random.Random(42)
    for cid in ["ahsa_salwa","ahsa_riyadh","abqaiq_salasil","batha_haradh"]:
        segs=[k for k in SEG if SEG[k]["corridor_id"]==cid]; N=min(32,len(segs)); step=len(segs)/N; st=rng.random()*step
        pick=[segs[int(st+i*step)] for i in range(N)]
        grid([(s,clearest(s),s.split("-")[1]) for s in pick], f"vis_{cid}.png", f"{cid}: systematic sample, 2.5x2.5 km, clearest 2023 Q3 scene (cyan=200 m buffer)")
        json.dump(pick,open(f"vis_{cid}.json","w"))
    print("ok")
