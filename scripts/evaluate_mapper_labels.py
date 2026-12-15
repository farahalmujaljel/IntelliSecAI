"""Score a completed reference-label table against candidate predictions.

Input must contain independent ``label`` and candidate ``predicted_label``
columns. Uncertain labels are excluded and reported, never coerced.
"""
from pathlib import Path
import argparse, json, pandas as pd

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--out",required=True); a=ap.parse_args()
    d=pd.read_csv(a.csv,dtype=str).fillna(""); req={"label","predicted_label"}
    if not req.issubset(d): raise SystemExit("required columns: label,predicted_label")
    x=d[d.label.isin(["sand","non-sand"]) & d.predicted_label.isin(["sand","non-sand"])].copy()
    tp=((x.label=="sand")&(x.predicted_label=="sand")).sum(); tn=((x.label=="non-sand")&(x.predicted_label=="non-sand")).sum(); fp=((x.label=="non-sand")&(x.predicted_label=="sand")).sum(); fn=((x.label=="sand")&(x.predicted_label=="non-sand")).sum()
    precision=tp/(tp+fp) if tp+fp else None; recall=tp/(tp+fn) if tp+fn else None; f1=2*precision*recall/(precision+recall) if precision is not None and recall is not None and precision+recall else None; iou=tp/(tp+fp+fn) if tp+fp+fn else None
    out={"rows":len(d),"scored_rows":len(x),"uncertain_or_unscored":len(d)-len(x),"confusion":{"tp":int(tp),"tn":int(tn),"fp":int(fp),"fn":int(fn)},"precision_sand":precision,"recall_sand":recall,"f1":f1,"iou_sand":iou,"dice":2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,"accuracy":(tp+tn)/len(x) if len(x) else None,"status":"evaluation_only_requires_independent_labels"}
    Path(a.out).write_text(json.dumps(out,indent=2)+"\n"); print(json.dumps(out,indent=2))
if __name__=="__main__": main()
