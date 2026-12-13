import json, pickle, numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from shapely.geometry import shape
from pyproj import Transformer
from analyze2b import SEG, C, NAME, matrix, STRICT, QS
from visual_labels import LABELS
inv=Transformer.from_crs(32639,4326,always_xy=True).transform
M=matrix(STRICT)
fig,ax=plt.subplots(figsize=(11,5.4))
segs=[];vals=[]
for k,s in SEG.items():
    xs,ys=zip(*shape(s["line_utm"]).coords); lon,lat=inv(np.array(xs),np.array(ys))
    segs.append(np.column_stack([lon,lat])); vals.append(np.nanmean(M[k]))
lc=LineCollection(segs,array=np.array(vals),cmap="YlOrBr",linewidths=6,clim=(0.5,1.0))
ax.add_collection(lc)
cols={"D":"#b2182b","S":"#f4a582","G":"#878787","K":"#4393c3","U":"#1a1a1a","F":"#1b7837"}
lab={"D":"Dune field","S":"Sand sheet","G":"Gravel / bare soil","K":"Sabkha","U":"Urban / industrial","F":"Farmland"}
for code in cols:
    pts=[SEG[k]["mid_lonlat"] for k,v in LABELS.items() if v==code]
    ax.scatter([p[0] for p in pts],[p[1] for p in pts],s=26,c=cols[code],edgecolors="white",linewidths=.6,zorder=5,label=f"Visual: {lab[code]}")
for c,off in zip(C,[(0.45,-0.12),(0,0.12),(0.45,0.0),(0,-0.13)]):
    ss=[s for k,s in SEG.items() if s["corridor_id"]==c]; m=ss[len(ss)//2]["mid_lonlat"]
    ax.text(m[0]+off[0],m[1]+off[1],NAME[c],fontsize=11,weight="bold",ha="center")
ax.set_xlim(46.5,51.9); ax.set_ylim(23.9,26.3); ax.set_aspect(1/np.cos(np.radians(25)))
ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude"); ax.grid(alpha=.25)
cb=fig.colorbar(lc,ax=ax,shrink=.7,pad=.01); cb.set_label("Spectral sand-like fraction of buffer (strict rule, 2021–25 mean)")
ax.legend(loc="lower left",fontsize=8.5,framealpha=.9)
ax.set_title("Four candidate corridors: spectral sand-like fraction per 1 km segment, with visual QA labels",fontsize=12)
fig.tight_layout(); fig.savefig("map_roads.png",dpi=110)
print("ok")
