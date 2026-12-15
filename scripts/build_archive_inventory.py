"""Summarize current archive coverage without changing writer checkpoints."""
from pathlib import Path
import csv, json
from collections import Counter

root=Path(__file__).resolve().parents[1]; out=root/'outputs/paper_2027'; sat=root/'outputs/satellite'
rows=[]
for p in sat.glob('**/coverage.csv'):
    try:
        for r in csv.DictReader(p.open()):
            q=r.get('quarter',''); seg=r.get('segment_id','');
            if '-' not in seg or not q: continue
            status=r.get('status','') or ('complete' if r.get('scenes_validated')==r.get('scenes_expected') else 'partial')
            if status=='complete': cls='complete'
            elif status.startswith('partial') or status=='exploratory_single_scene': cls='partial'
            else: cls='missing'
            rows.append({'corridor_id':seg.rsplit('-',1)[0],'segment_id':seg,'quarter':q,'archive_status':cls,'processing_substitutions':r.get('processing_substitutions',''),'scenes_validated':r.get('scenes_validated',''),'scenes_expected':r.get('scenes_expected',''),'valid_fraction':r.get('valid_fraction',''),'source':str(p.relative_to(root))})
    except (OSError, csv.Error): pass
seen={}
for r in rows: seen[(r['segment_id'],r['quarter'])]=r
rows=list(seen.values()); targets=list(csv.DictReader((root/'outputs/exploratory/real_targets/targets.csv').open()))
target_keys={(r['segment_id'],r['quarter']):r for r in targets}
for r in rows:
    t=target_keys.get((r['segment_id'],r['quarter']))
    r['provisionally_eligible']='yes' if t and t.get('qa_status')=='eligible' else 'no'
    r['target_composite_status']=t.get('composite_status','missing') if t else 'missing'
fields=list(rows[0]) if rows else []
with (out/'archive_observation_inventory.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(sorted(rows,key=lambda x:(x['corridor_id'],x['quarter'],x['segment_id'])))
summary=Counter(r['archive_status'] for r in rows); summary.update({'provisionally_eligible':sum(r['provisionally_eligible']=='yes' for r in rows),'substituted_observations':sum(bool(r['processing_substitutions'] and r['processing_substitutions']!='0') for r in rows)})
(out/'archive_observation_inventory.json').write_text(json.dumps({'deduplicated_observations':len(rows),'counts':dict(summary),'target_count':len(targets),'note':'Inventory is observational/provisional; missing rows are not fabricated.'},indent=2))
print(json.dumps({'deduplicated_observations':len(rows),'counts':dict(summary),'targets':len(targets)},indent=2))
