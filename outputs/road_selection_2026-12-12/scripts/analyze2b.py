import pickle, json, collections, csv, itertools
import numpy as np
from visual_labels import LABELS
import glob
_roles=pickle.load(open("roles.pkl","rb")); _rows=[]
for f in glob.glob("shards/*.pkl"): _rows+=pickle.load(open(f,"rb"))
for r in _rows: r["role"]=_roles[(r["segment_id"],r["item"])]
P={"rows":_rows,"fails":[]}
G=json.load(open("geometry.json"))
SEG={s["segment_id"]:s for s in G["segments"]}
C=["ahsa_salwa","ahsa_riyadh","abqaiq_salasil","batha_haradh"]
NAME={"ahsa_salwa":"Al-Ahsa–Salwa","ahsa_riyadh":"Al-Ahsa–Riyadh","abqaiq_salasil":"Abqaiq–Salasil","batha_haradh":"Al-Batha–Haradh"}
QS=[f"{y}Q{k}" for y in range(2021,2026) for k in range(1,5)]
GEOM_BAD={"ahsa_salwa-s0153","ahsa_riyadh-s0328","abqaiq_salasil-s0047","batha_haradh-s0261","abqaiq_salasil-s0036","abqaiq_salasil-s0038","batha_haradh-s0001","batha_haradh-s0003"}
WEATHER_BAD={"ahsa_salwa-s0151"}
V=list(csv.DictReader(open("segment_quarter_validity.csv")))
MEDVALID={(r["segment_id"],r["quarter"]):float(r["med_valid"]) for r in V}
prim={(r["segment_id"],r["quarter"]):r for r in P["rows"] if r["role"]=="primary"}
reps=[r for r in P["rows"] if r["role"]=="repeat"]
DEFAULT="0.12_0.2_99"; STRICT="0.12_0.15_1.15"
CFGS=sorted(next(iter(prim.values()))["grid"].keys())
def fr(r,cfg): return r["grid"][cfg]/r["n_valid"] if r and r["n_valid"] else np.nan
def scene_valid(r): return r["n_valid"]/r["n_inside"] if r and r["n_inside"] else 0
def matrix(cfg, vmin=0.0):
    M={}
    for s in SEG:
        M[s]=np.array([fr(prim.get((s,q)),cfg) if scene_valid(prim.get((s,q)))>=vmin else np.nan for q in QS])
    return M
NONDESERT=set()
def stats(M, exclude=frozenset()):
    out={}
    for c in C:
        segs=[s for s in SEG if SEG[s]["corridor_id"]==c and s not in exclude]
        A=np.array([M[s] for s in segs]); w=np.array([SEG[s]["length_m"] for s in segs])
        with np.errstate(all="ignore"):
            sm=np.nanmean(A,axis=1); ok=~np.isnan(sm)
            d=np.diff(A,axis=1)
        out[c]=dict(prevalence=float(np.sum(sm[ok]*w[ok])/np.sum(w[ok])), share_ge50=float(np.mean(sm[ok]>=.5)),share_ge80=float(np.mean(sm[ok]>=.8)),
            between_sd=float(np.nanstd(sm)), within_sd=float(np.nanmean(np.nanstd(A,axis=1))), mean_abs_dq=float(np.nanmean(np.abs(d))),
            share_dq10=float(np.nanmean(np.abs(d)[~np.isnan(d)]>=.10)), n_seg=len(segs), n_obs=int((~np.isnan(A)).sum()))
    return out
if __name__=="__main__":
    R={}
    print("rows",len(P["rows"]),"primary",len(prim),"repeat",len(reps),"fails",len(P["fails"]))
    # non-desert context proxy: mean vegetation share >=5% of valid pixels (spectral) -- reported, used only as exclusion variant
    veg={s:np.nanmean([prim[(s,q)]["n_veg"]/max(1,prim[(s,q)]["n_valid"]) for q in QS if (s,q) in prim]) for s in SEG}
    NONDESERT={s for s,v in veg.items() if v>=0.05}
    R["nondesert_counts"]={c:sum(1 for s in NONDESERT if s.startswith(c)) for c in C}
    for name,cfg in [("default_repo_rule",DEFAULT),("strict",STRICT)]:
        R[name]=stats(matrix(cfg))
    # repeatability: |primary - repeat| same segment-quarter, strict rule
    rep={c:[] for c in C}
    for r in reps:
        p=prim.get((r["segment_id"],r["quarter"]))
        if p: rep[SEG[r["segment_id"]]["corridor_id"]].append(abs(fr(p,STRICT)-fr(r,STRICT)))
    R["repeat_abs_diff"]={c:((float(np.nanmean(v)),float(np.nanpercentile(v,90)),len(v)) if v else None) for c,v in rep.items()}
    # robustness
    excl={"none":frozenset(),"geom_weather":frozenset(GEOM_BAD|WEATHER_BAD),"geom_weather_nondesert":frozenset(GEOM_BAD|WEATHER_BAD|NONDESERT)}
    ranks=collections.Counter(); firsts=collections.Counter(); allrank=[]
    for cfg in CFGS:
        for vmin in (0.5,0.8,0.95):
            M=matrix(cfg,vmin)
            for en,ex in excl.items():
                st=stats(M,ex); order=sorted(C,key=lambda c:-st[c]["prevalence"])
                firsts[order[0]]+=1; allrank.append((cfg,vmin,en,order,{c:st[c]["prevalence"] for c in C},{c:st[c]["mean_abs_dq"] for c in C}))
    R["robust_first_counts"]=dict(firsts); R["robust_n"]=len(allrank)
    R["robust_rank_by_cfg"]=allrank
    # by sand config only (no exclusions, vmin .8)
    R["prev_by_cfg"]={cfg:{c:v["prevalence"] for c,v in stats(matrix(cfg,0.8)).items()} for cfg in CFGS}
    # invalid vs valid
    Ms=matrix(STRICT)
    def segmean(s): return float(np.nanmean(Ms[s]))
    R["sand_geom_bad"]={s:segmean(s) for s in sorted(GEOM_BAD|WEATHER_BAD)}
    cloudy=[(s,q) for (s,q),v in MEDVALID.items() if v<0.5]
    R["cloudy_segq"]=collections.Counter(SEG[s]["corridor_id"] for s,q in cloudy)
    R["cloudy_vs_rest"]={c:(float(np.nanmean([fr(prim.get((s,q)),STRICT) for s,q in cloudy if s.startswith(c)])) if any(s.startswith(c) for s,q in cloudy) else None,
                            float(np.nanmean([fr(prim[k],STRICT) for k in prim if k[0].startswith(c) and k not in set(cloudy)]))) for c in C}
    # spectral vs visual (2023Q3 primary scene for sampled segments)
    sv=collections.defaultdict(list)
    for s,lab in LABELS.items():
        r=prim.get((s,"2023Q3"))
        if r: sv[lab].append((fr(r,DEFAULT),fr(r,STRICT),fr(r,"0.25_0.15_1.15")))
    R["spectral_by_visual"]={k:[float(np.mean([x[i] for x in v])) for i in range(3)]+[len(v)] for k,v in sv.items()}
    # temporal corridor means
    R["temporal"]={c:[float(np.nanmean([Ms[s][i] for s in SEG if s.startswith(c)])) for i in range(len(QS))] for c in C}
    R["temporal_default"]={c:[float(np.nanmean([matrix(DEFAULT)[s][i] for s in SEG if s.startswith(c)])) for i in range(len(QS))] for c in C} if False else None
    pickle.dump(R,open("results.pkl","wb"))
    for k in ["nondesert_counts","default_repo_rule","strict","repeat_abs_diff","robust_first_counts","robust_n","cloudy_segq","cloudy_vs_rest","spectral_by_visual","sand_geom_bad"]:
        v=R[k]
        if isinstance(v,dict) and v and isinstance(next(iter(v.values())),dict):
            print("==",k); [print("  ",c,{a:round(b,3) if isinstance(b,float) else b for a,b in x.items()}) for c,x in v.items()]
        else: print("==",k,v)
