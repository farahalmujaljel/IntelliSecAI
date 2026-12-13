import pickle, json, csv, numpy as np, html, collections
from pathlib import Path
from stats_extra import visual
R=pickle.load(open("results.pkl","rb")); VIS=visual()
V=list(csv.DictReader(open("segment_quarter_validity.csv")))
C=["batha_haradh","ahsa_salwa","abqaiq_salasil","ahsa_riyadh"]
NAME={"ahsa_salwa":"Al-Ahsa–Salwa","ahsa_riyadh":"Al-Ahsa–Riyadh","abqaiq_salasil":"Abqaiq–Salasil (Buqayq–Salisil)","batha_haradh":"Al-Batha–Haradh"}
SHORT={"ahsa_salwa":"Salwa","ahsa_riyadh":"Riyadh","abqaiq_salasil":"Abqaiq–Salasil","batha_haradh":"Batha–Haradh"}
LEN={"ahsa_salwa":152.7,"ahsa_riyadh":327.8,"abqaiq_salasil":46.2,"batha_haradh":260.7}
NSEG={"ahsa_salwa":153,"ahsa_riyadh":328,"abqaiq_salasil":47,"batha_haradh":261}
QS=[f"{y}Q{k}" for y in range(2021,2026) for k in range(1,5)]
def pc(x,d=0): return "–" if x is None or (isinstance(x,float) and np.isnan(x)) else f"{100*x:.{d}f}%"
val={}
for c in C:
    rr=[r for r in V if r["corridor_id"]==c]
    nd=np.array([float(r["n_dates"]) for r in rr]); c80=np.array([float(r["n_clear80"]) for r in rr]); b=np.array([float(r["best_valid"]) for r in rr])
    tot=sum(float(r["px_total"]) for r in rr)
    val[c]=dict(segq=len(rr),valid95=float((b>=.95).mean()),dates=np.median(nd),clear=np.median(c80),clearmin=int(c80.min()),
                cloud=sum(float(r["px_cloud"]) for r in rr)/tot,
                byq=[float(np.mean([float(r["n_clear80"]) for r in rr if r["quarter"]==q])) for q in QS])
S=R["strict"]; D=R["default_repo_rule"]; REP=R["repeat_abs_diff"]
geom={"ahsa_salwa":["s0153 short terminal"],"ahsa_riyadh":["s0328 short terminal"],"abqaiq_salasil":["s0047 short terminal","s0036/s0038 buffers overlap 66%"],"batha_haradh":["s0261 short terminal","s0001/s0003 buffers overlap 21%"]}
weather={"ahsa_salwa":"s0151: all 20 quarters rejected (non-finite ERA5-Land cell, repo docs)"}
fails={"ahsa_riyadh":8,"ahsa_salwa":2,"abqaiq_salasil":1,"batha_haradh":1}
cl=R["cloudy_segq"]
data=dict(QS=QS,roads=[dict(id=c,name=SHORT[c],temporal=[None if np.isnan(x) else round(100*x,2) for x in R["temporal"][c]],clear=[round(x,1) for x in val[c]["byq"]]) for c in C])
first=R["robust_first_counts"]; n_rob=R["robust_n"]
def bar_row(c):
    v=VIS[c]["counts"]; n=VIS[c]["n"]; order=[("D","dune"),("S","sheet"),("G","gravel"),("K","sabkha"),("F","farm"),("U","urban")]
    segs="".join(f'<i class="{k}" style="width:{100*v.get(k,0)/n:.2f}%" title="{lab}: {v.get(k,0)}"></i>' for k,lab in order if v.get(k,0))
    return f'<div class="brow"><b>{SHORT[c]}</b><div class="bar">{segs}</div><span>{v.get("D",0)}/{n} dune</span></div>'
rows="".join(bar_row(c) for c in C)
def tr(c):
    v=VIS[c]; s=S[c]; d=D[c]; lo,hi=v["dune_ci"]; elo,ehi=v["est_dune_ci"]
    inv=len(geom.get(c,[]))+ (1 if c in weather else 0)
    return f"""<tr><td>{SHORT[c]}</td><td>{NSEG[c]} / {LEN[c]:.0f} km</td><td><b>{pc(v['dune_share'])}</b> <small>({pc(lo)}–{pc(hi)})</small></td>
<td><b>{v['est_dune_segments']:.0f}</b> <small>({elo:.0f}–{ehi:.0f})</small></td><td>{pc(v['sand_dom_share'])}</td><td>{pc(1-v['desert_share'])}</td>
<td>{pc(d['prevalence'],1)}</td><td>{pc(s['prevalence'],1)}</td><td>{pc(val[c]['valid95'],1)}</td><td>{val[c]['clear']:.0f} <small>(min {val[c]['clearmin']})</small></td><td>{inv}</td></tr>"""
table="".join(tr(c) for c in C)
def rep(c):
    x=REP.get(c); return "–" if not x else f"{100*x[0]:.1f} pp"
temp_rows="".join(f"<tr><td>{SHORT[c]}</td><td>{100*S[c]['between_sd']:.1f} pp</td><td>{100*S[c]['mean_abs_dq']:.1f} pp</td><td>{rep(c)}</td><td>{pc(S[c]['share_dq10'])}</td></tr>" for c in C)
rob_rows="".join(f'<div class="brow"><b>{SHORT[c]}</b><div class="bar"><i class="D" style="width:{100*first.get(c,0)/n_rob:.1f}%"></i></div><span>{first.get(c,0)} of {n_rob}</span></div>' for c in C)
sv=R["spectral_by_visual"]; LAB={"D":"Dune field","S":"Sand sheet","G":"Gravel / bare soil","K":"Sabkha","F":"Farmland","U":"Urban / industrial"}
sv_rows="".join(f"<tr><td>{LAB[k]}</td><td>{sv[k][3]}</td><td>{pc(sv[k][0])}</td><td>{pc(sv[k][1])}</td><td>{pc(sv[k][2])}</td></tr>" for k in ["D","S","G","K","F","U"] if k in sv)
gb=R["sand_geom_bad"]
inv_rows="".join(f"<tr><td>{SHORT[c]}</td><td>{'; '.join(geom.get(c,[]))}</td><td>{weather.get(c,'none')}</td><td>{cl.get(c,0)} of {val[c]['segq']}</td><td>{fails[c]} of the 9,195 scene reads</td><td>0</td></tr>" for c in C)
cvr=R["cloudy_vs_rest"]
html_out=open("page_template.html").read()
for k,v in dict(ROWS=rows,TABLE=table,TEMPROWS=temp_rows,ROBROWS=rob_rows,SVROWS=sv_rows,INVROWS=inv_rows,DATA=json.dumps(data),
                NROB=str(n_rob),FIRST_B=str(first.get("batha_haradh",0)),FIRST_S=str(first.get("ahsa_salwa",0)),FIRST_A=str(first.get("abqaiq_salasil",0)),FIRST_R=str(first.get("ahsa_riyadh",0)),
                CLOUD_R=pc(cvr["ahsa_riyadh"][0]) ,REST_R=pc(cvr["ahsa_riyadh"][1]),
                REPB=rep("batha_haradh"),REPS=rep("ahsa_salwa"),
                ).items():
    html_out=html_out.replace("{{"+k+"}}",v)
assert "{{" not in html_out, [l for l in html_out.split("\n") if "{{" in l][:3]
output_path = Path(__file__).resolve().parent.parent / "index.html"
output_path.write_text(html_out)
print("written", len(html_out))
