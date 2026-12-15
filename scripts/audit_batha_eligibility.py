"""Audit provisional next-quarter eligibility without changing model experiments."""
from pathlib import Path
from collections import Counter
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/paper_2027"

def prev(q):
    y, n = int(q[:4]), int(q[-1])
    return f"{y-1}Q4" if n == 1 else f"{y}Q{n-1}"

def nxt(q):
    y, n = int(q[:4]), int(q[-1])
    return f"{y+1}Q1" if n == 4 else f"{y}Q{n+1}"

def main():
    targets = pd.read_csv(ROOT / "outputs/exploratory/real_targets/targets.csv")
    panel = pd.read_csv(ROOT / "outputs/exploratory/real_targets/panel.csv")
    weather = pd.read_csv(ROOT / "data/processed/weather_archive.csv")
    target = {(r.corridor_id, r.segment_id, r.quarter): r for r in targets.itertuples()}
    weather_keys = {(r.corridor_id, r.segment_id, r.issue_quarter) for r in weather.itertuples()}
    rows = []
    for cor in sorted(targets.corridor_id.unique()):
        for seg in sorted(targets.loc[targets.corridor_id == cor, "segment_id"].unique()):
            quarters = sorted(q for c, s, q in target if c == cor and s == seg)
            for issue in quarters:
                target_q, lag_q = nxt(issue), prev(issue)
                cur = target.get((cor, seg, issue)); tar = target.get((cor, seg, target_q)); lag = target.get((cor, seg, lag_q))
                seasonal = target.get((cor, seg, f"{int(target_q[:4])-1}{target_q[4:]}"))
                flags = {
                    "available_target": tar is not None, "current_feature": cur is not None,
                    "historical_lag": lag is not None, "seasonal_lag": seasonal is not None,
                    "weather": (cor, seg, issue) in weather_keys,
                    "coverage": bool(cur and tar and float(cur.valid_coverage) >= .8 and float(tar.valid_coverage) >= .8),
                    "scene_complete": bool(cur and tar and cur.composite_status == "complete" and tar.composite_status == "complete"),
                    "substitution_ok": bool(cur and tar and cur.qa_status == "eligible" and tar.qa_status == "eligible"),
                }
                basic = all(flags[k] for k in ("available_target", "current_feature", "historical_lag", "weather", "coverage", "scene_complete", "substitution_ok"))
                seasonal_ok = basic and flags["seasonal_lag"]
                rows.append({"corridor_id": cor, "segment_id": seg, "issue_quarter": issue, "target_quarter": target_q, **flags, "basic_model": basic, "seasonal_model": seasonal_ok, "common_sample": seasonal_ok, "exclusion_reason": ";".join(k for k, v in flags.items() if not v)})
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT / "batha_eligibility_pairs.csv", index=False)
    funnel = []
    stages = ["available_target", "current_feature", "historical_lag", "seasonal_lag", "weather", "coverage", "scene_complete", "substitution_ok"]
    for cor in sorted(frame.corridor_id.unique()):
        f = frame[frame.corridor_id == cor]; rec = {"corridor_id": cor, "available_unique_segment_quarters": len(f)}
        for i, stage in enumerate(stages):
            rec[stage] = int(f[stages[:i+1]].all(axis=1).sum())
        rec.update({"basic_model": int(f.basic_model.sum()), "seasonal_model": int(f.seasonal_model.sum()), "common_sample": int(f.common_sample.sum())})
        funnel.append(rec)
    pd.DataFrame(funnel).to_csv(OUT / "batha_eligibility_funnel.csv", index=False)
    reasons = Counter((r.corridor_id, r.exclusion_reason) for r in frame.itertuples() if r.exclusion_reason)
    pd.DataFrame([{"corridor_id": c, "exclusion_reason": reason, "count": n} for (c, reason), n in sorted(reasons.items())]).to_csv(OUT / "forecasting_pair_exclusion_reasons.csv", index=False)
    matrix = []
    for cor in ("ahsa_salwa", "batha_haradh"):
        for year in range(2021, 2026):
            for q in range(1, 5):
                quarter = f"{year}Q{q}"; sub = targets[(targets.corridor_id == cor) & (targets.quarter == quarter)]
                matrix.append({"corridor_id": cor, "quarter": quarter, "target_rows": len(sub), "complete_targets": int((sub.composite_status == "complete").sum()), "partial_targets": int((sub.composite_status == "partial").sum()), "eligible_targets": int((sub.qa_status == "eligible").sum()), "basic_pairs": int(((frame.corridor_id == cor) & (frame.target_quarter == quarter) & frame.basic_model).sum()), "common_pairs": int(((frame.corridor_id == cor) & (frame.target_quarter == quarter) & frame.common_sample).sum()), "role": "validation" if year == 2024 else ("test_sealed" if year == 2025 else "development")})
    pd.DataFrame(matrix).to_csv(OUT / "corridor_quarter_forecasting_readiness.csv", index=False)
    (OUT / "batha_eligibility_summary.json").write_text(json.dumps({"funnel": funnel, "note": "All targets are provisional mapper-derived; 2025 target values were not used."}, indent=2))
    print(json.dumps(funnel, indent=2))

if __name__ == "__main__": main()
