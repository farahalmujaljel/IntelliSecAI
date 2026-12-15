"""Validate completed independent annotation CSVs without scoring them."""
from pathlib import Path
import argparse, pandas as pd

REQUIRED = ["reference_id","corridor_id","segment_id","quarter","label","confidence","annotator","reviewer","review_status"]
LABELS = {"sand","non-sand","uncertain",""}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--out", default="")
    a=ap.parse_args(); d=pd.read_csv(a.csv, dtype=str).fillna("")
    missing=[c for c in REQUIRED if c not in d.columns]
    errors=[]
    if missing: errors.append("missing columns: "+", ".join(missing))
    else:
        bad=sorted(set(d.label)-LABELS)
        if bad: errors.append("invalid labels: "+", ".join(bad))
        for c in ["reference_id","corridor_id","segment_id","quarter"]:
            if (d[c].str.strip()=="").any(): errors.append(f"blank {c}")
        if d.reference_id.duplicated().any(): errors.append("duplicate reference_id")
    result={"rows":len(d),"errors":errors,"complete_labels":int((d.label!="").sum()),"label_counts":d.label.value_counts().to_dict()}
    print(result)
    if a.out: Path(a.out).write_text(__import__('json').dumps(result,indent=2)+"\n")
    raise SystemExit(1 if errors else 0)
if __name__ == "__main__": main()
