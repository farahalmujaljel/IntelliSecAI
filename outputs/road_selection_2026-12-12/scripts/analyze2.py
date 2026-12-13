import pickle, json, collections, csv, math
import numpy as np
from visual_labels import LABELS
P=pickle.load(open("pass2.pkl","rb")); G=json.load(open("geometry.json"))
SEG={s["segment_id"]:s for s in G["segments"]}
C=["ahsa_salwa","ahsa_riyadh","abqaiq_salasil","batha_haradh"]
QS=[f"{y}Q{k}" for y in range(2021,2026) for k in range(1,5)]
GEOM_BAD={"ahsa_salwa-s0153","ahsa_riyadh-s0328","abqaiq_salasil-s0047","batha_haradh-s0261","abqaiq_salasil-s0036","abqaiq_salasil-s0038","batha_haradh-s0001","batha_haradh-s0003"}
WEATHER_BAD={"ahsa_salwa-s0151"}
top=P["top"]; rows=[r for r in P["rows"] if (r["segment_id"],r["item"]) in top]
chiprows=[r for r in P["rows"]]
bad_inside=[r for r in rows if not (2500<r["n_inside"]<6000) and SEG[r["segment_id"]]["length_m"]>900]
print("rows",len(rows),"fails",len(P["fails"]),"abnormal n_inside",len(bad_inside))
def frac(r,key): return r[key]/r["n_valid"] if r["n_valid"] else np.nan
def gfrac(r,cfg): return r["grid"][cfg]/r["n_valid"] if r["n_valid"] else np.nan
by=collections.defaultdict(list)
for r in rows: by[(r["segment_id"],r["quarter"])].append(r)
def table(fn):
    """segment x quarter matrix of median-over-scenes fraction"""
    M={}
    for seg in SEG:
        M[seg]=np.array([np.nanmedian([fn(r) for r in by[(seg,q)]]) if by.get((seg,q)) else np.nan for q in QS])
    return M
def corridor_stats(M, exclude=set(), label=""):
    out={}
    for c in C:
        segs=[s for s in SEG if SEG[s]["corridor_id"]==c and s not in exclude]
        A=np.array([M[s] for s in segs]); w=np.array([SEG[s]["length_m"] for s in segs])  # buffer area ∝ length
        segmean=np.nanmean(A,axis=1)            # equal weight per quarter
        prevalence=np.nansum(segmean*w)/np.sum(w[~np.isnan(segmean)])
        d=np.diff(A,axis=1)
        out[c]=dict(prevalence=prevalence, share_ge50=np.mean(segmean>=0.5), share_ge80=np.mean(segmean>=0.8),
                    between_sd=np.nanstd(segmean), within_sd=np.nanmean(np.nanstd(A,axis=1)),
                    mean_abs_dq=np.nanmean(np.abs(d)), share_dq_ge10pp=np.nanmean(np.abs(d)>=0.10),
                    n_segments=len(segs), missing_segq=int(np.isnan(A).sum()))
    return out
if __name__=="__main__":
    Ms={"repo_provisional":table(lambda r:frac(r,"n_repo")),"strict":table(lambda r:frac(r,"n_strict")),
        "veg":table(lambda r:frac(r,"n_veg")),"evap":table(lambda r:frac(r,"n_evap")),"dark":table(lambda r:frac(r,"n_dark")),
        "bsi_pos":table(lambda r:frac(r,"n_bsi_pos"))}
    pickle.dump(Ms,open("matrices.pkl","wb"))
    for k,M in Ms.items():
        print("==",k)
        for c,v in corridor_stats(M).items(): print(f"  {c:15s} "+" ".join(f"{a}={b:.3f}" if isinstance(b,float) else f"{a}={b}" for a,b in v.items()))
