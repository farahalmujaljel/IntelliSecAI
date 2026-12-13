import csv, collections, numpy as np
R=list(csv.DictReader(open("segment_quarter_validity.csv")))
for r in R:
    for k,v in r.items():
        if k not in("corridor_id","segment_id","quarter"): r[k]=float(v)
C=["ahsa_salwa","ahsa_riyadh","abqaiq_salasil","batha_haradh"]
for c in C:
    rr=[r for r in R if r["corridor_id"]==c]
    nd=np.array([r["n_dates"] for r in rr]); b=np.array([r["best_valid"] for r in rr]); c80=np.array([r["n_clear80"] for r in rr]); mv=np.array([r["med_valid"] for r in rr])
    tot=sum(r["px_total"] for r in rr)
    inv={k:round(100*sum(r[k] for r in rr)/tot,2) for k in ["px_cloud","px_shadow","px_dark","px_defect","px_snow"]}
    flag=sum(r["px_flag_on_clear_tiles"] for r in rr)/max(1,sum(r["px_on_clear_tiles"] for r in rr))
    pv=sum(r['px_valid'] for r in rr)
    print(f"{c:15s} segq={len(rr)} dates/segq med={np.median(nd):.0f} min={nd.min():.0f} | best>=0.95:{(b>=.95).mean():.3f} >=0.8:{(b>=.8).mean():.3f} | clear80 dates med={np.median(c80):.0f} min={c80.min():.0f} p5={np.percentile(c80,5):.0f} | median scene valid={np.median(mv):.3f}")
    print("   invalid share of scene-pixels %:",inv,"valid %.1f%%"%(100*pv/tot),"| cloud/snow flags on tiles<1%% cloud: %.3f%%"%(flag*100))
    print("   SCL of valid px %:",{k:round(100*sum(r[k] for r in rr)/pv,2) for k in ["px_veg","px_bare","px_water","px_unclass"]})
    worst=sorted(rr,key=lambda r:r["med_valid"])[:4]
    print("   lowest median-valid segq:",[(r["segment_id"],r["quarter"],round(r["med_valid"],2),round(r["best_valid"],2)) for r in worst])
