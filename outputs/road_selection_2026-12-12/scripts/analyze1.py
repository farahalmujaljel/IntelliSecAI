import pickle, json, collections, numpy as np, csv
P=pickle.load(open("pass1.pkl","rb")); G=json.load(open("geometry.json"))
SEG={s["segment_id"]:s for s in G["segments"]}
VALID=[4,5,6,7]
def q(dt): return f"{dt[:4]}Q{(int(dt[5:7])-1)//3+1}"
QS=[f"{y}Q{k}" for y in range(2021,2026) for k in range(1,5)]
# dedupe per (segment, date): keep record with most non-nodata pixels
best={}
for seg,iid,dt,cc,epsg,cnt in P["records"]:
    key=(seg,dt[:10]); data=cnt[1:].sum()
    if key not in best or data>best[key][1][1:].sum(): best[key]=(dt,cnt,cc,iid)
segq=collections.defaultdict(list)
for (seg,day),(dt,cnt,cc,iid) in best.items(): segq[(seg,q(dt))].append((cnt,cc))
rows=[]
for seg in SEG:
    for qq in QS:
        recs=segq.get((seg,qq),[])
        obs=[(c,cc) for c,cc in recs if c.sum()>0 and c[0]/c.sum()<0.5]   # observed (<50% swath nodata)
        vf=[c[VALID].sum()/c.sum() for c,cc in obs]
        tot=sum((c for c,_ in obs), np.zeros(12,np.int64))
        rows.append(dict(corridor_id=SEG[seg]["corridor_id"],segment_id=seg,quarter=qq,n_dates=len(obs),
            n_clear80=sum(v>=0.8 for v in vf),n_clear95=sum(v>=0.95 for v in vf),best_valid=max(vf) if vf else 0.0,
            med_valid=float(np.median(vf)) if vf else 0.0,
            px_total=int(tot.sum()),px_valid=int(tot[VALID].sum()),px_cloud=int(tot[[8,9,10]].sum()),px_shadow=int(tot[3]),
            px_dark=int(tot[2]),px_defect=int(tot[1]),px_snow=int(tot[11]),px_nodata=int(tot[0]),
            px_veg=int(tot[4]),px_bare=int(tot[5]),px_water=int(tot[6]),px_unclass=int(tot[7]),
            # bright-surface misflag diagnostic: cloud/snow flags on dates whose tile cloud cover <1%
            px_flag_on_clear_tiles=int(sum(c[[8,9,10,11]].sum() for c,cc in obs if cc is not None and cc<1)),
            px_on_clear_tiles=int(sum(c.sum() for c,cc in obs if cc is not None and cc<1))))
with open("segment_quarter_validity.csv","w",newline="") as f:
    w=csv.DictWriter(f,list(rows[0])); w.writeheader(); w.writerows(rows)
print("rows",len(rows),"fails",len(P["fails"]), P["fails"][:3])
