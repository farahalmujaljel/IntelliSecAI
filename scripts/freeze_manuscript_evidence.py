from __future__ import annotations
import csv, hashlib, json, os, platform, shutil, subprocess, sys
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/paper_2027/manuscript_evidence'
SRC = ROOT / 'outputs/exploratory'

def sha256(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def readcsv(p):
    with open(p, newline='') as f: return list(csv.DictReader(f))
def writecsv(p, rows, fields):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src,dst)

for d in ['data_summary','methodology','tables','figures','models','validation','limitations','reproducibility']:
    (OUT/d).mkdir(parents=True, exist_ok=True)

panel=readcsv(SRC/'real_targets/panel.csv')
pred=readcsv(SRC/'development_models_expanded/validation_predictions.csv')
metrics=json.loads((SRC/'development_models_expanded/model_comparison.json').read_text())
cv=readcsv(SRC/'development_models_expanded/expanding_window_cv.csv')

# Exact source copies used by the package.
for rel in ['real_targets/panel.csv','real_targets/targets.csv','real_targets/matched_split.csv','real_targets/target_manifest.json','real_targets/split_support.json','development_models/metrics.json','development_models/metrics.csv','development_models_expanded/model_comparison.json','development_models_expanded/model_comparison.csv','development_models_expanded/validation_predictions.csv','development_models_expanded/coefficients_and_importance.csv','development_models_expanded/expanding_window_cv.csv','development_models_expanded/audit_and_manifest.json']:
    copy(SRC/rel, OUT/'data_summary'/Path(rel).name)

fields=['model','n','mae_pp','rmse_pp','r2','bias_pp','change_mae_pp','change_rmse_pp','improvement_vs_persistence_pct']
rows=[]
for m in metrics:
    rows.append({k:m.get(k,'') for k in fields})
writecsv(OUT/'tables/model_comparison_complete.csv',rows,fields)

q=Counter(r['issue_quarter'] for r in panel)
roles=Counter()
for r in pred: roles[r['model']]+=1
summary=[
 {'statistic':'panel_rows','value':len(panel),'source':'real_targets/panel.csv'},
 {'statistic':'unique_segments','value':len({r['segment_id'] for r in panel}),'source':'real_targets/panel.csv'},
 {'statistic':'corridors_in_panel','value':','.join(sorted({r['corridor_id'] for r in panel})),'source':'real_targets/panel.csv'},
 {'statistic':'matched_forecasting_pairs','value':891,'source':'development_models_expanded/audit_and_manifest.json'},
 {'statistic':'training_observations','value':778,'source':'development_models_expanded/audit_and_manifest.json'},
 {'statistic':'validation_observations','value':113,'source':'development_models_expanded/audit_and_manifest.json'},
 {'statistic':'validation_quarter','value':'2023Q1','source':'development_models_expanded/audit_and_manifest.json'},
 {'statistic':'quarter_counts_issue_quarter','value':json.dumps(dict(sorted(q.items()))),'source':'real_targets/panel.csv'},
]
writecsv(OUT/'data_summary/dataset_summary.csv',summary,['statistic','value','source'])

feature_rows=[]
for name,desc,group in [
 ('sand_percent','current provisional sand coverage (%)','historical_sand / satellite'),('sand_lag2','two-quarter lag sand coverage (%)','historical_sand'),
 ('season_sin','sine seasonal encoding','satellite'),('season_cos','cosine seasonal encoding','satellite'),
 ('weather_wind_mean_ms','quarterly mean wind speed (m/s)','weather'),('weather_wind_max_ms','quarterly maximum wind speed (m/s)','weather'),
 ('weather_temperature_mean_k','quarterly mean temperature (K)','weather'),('weather_dewpoint_mean_k','quarterly mean dewpoint (K)','weather'),
 ('weather_rainfall_sum_m','quarterly rainfall sum (m)','weather'),('weather_relative_humidity_mean','quarterly mean relative humidity (%)','weather'),
 ('weather_u10_mean_ms','quarterly mean eastward wind component (m/s)','weather'),('weather_v10_mean_ms','quarterly mean northward wind component (m/s)','weather')]:
    feature_rows.append({'feature':name,'description':desc,'group':group,'source':'real_targets/panel.csv'})
writecsv(OUT/'data_summary/feature_dictionary.csv',feature_rows,['feature','description','group','source'])

commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
files=[]
for p in sorted(OUT.rglob('*')):
    if p.is_file() and p.name not in {'ARTIFACT_MANIFEST.json','RESEARCH_CHECKPOINT.json'}:
        files.append({'path':str(p.relative_to(ROOT)),'sha256':sha256(p),'bytes':p.stat().st_size})
manifest={'checkpoint_type':'manuscript_evidence_freeze','created_utc':'2026-12-15','git_commit':commit,'python':sys.version.split()[0],'platform':platform.platform(),'source_artifacts':files,'authoritative_final_evaluation_protocol_modified':False,'models_retrained':False}
(OUT/'reproducibility/ARTIFACT_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
(OUT/'reproducibility/RESEARCH_CHECKPOINT.json').write_text(json.dumps({'git_commit':commit,'source_roots':['outputs/exploratory/real_targets','outputs/exploratory/development_models','outputs/exploratory/development_models_expanded','outputs/paper_2027'],'dataset_hashes':{'panel.csv':sha256(SRC/'real_targets/panel.csv'),'targets.csv':sha256(SRC/'real_targets/targets.csv'),'validation_predictions.csv':sha256(SRC/'development_models_expanded/validation_predictions.csv')},'model_artifact_hashes':[],'dependency_lock_sha256':sha256(ROOT/'requirements-lock.txt'),'frozen':True},indent=2)+'\n')
