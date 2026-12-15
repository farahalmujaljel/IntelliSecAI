"""Create an annotation-ready, unlabeled stratified review packet."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
src = ROOT / "outputs/review/target_validation_provisional/detailed_diagnostics/segment_quarter_diagnostics.csv"
out = ROOT / "outputs/review/target_validation_provisional/annotation_ready"
out.mkdir(parents=True, exist_ok=True)
d = pd.read_csv(src)
d = d[d["status"].isin(["complete", "partial"])].copy()
d["stratum"] = "heterogeneous"
d.loc[d.sand_percent >= 99.999, "stratum"] = "saturated_100pct"
d.loc[(d.sand_percent < 95) & (d.sand_percent > 5), "stratum"] = "mixed"
d.loc[d.sand_percent <= 5, "stratum"] = "non_sand_candidate"
d["processing_flag"] = "exact_or_unflagged"
d.loc[d.processing_substitutions > 0, "processing_flag"] = "other_processing_flagged"
parts=[]
for (corr, st), g in d.groupby(["corridor_id","stratum"], sort=True):
    parts.append(g.sort_values(["sand_percent","segment_id","quarter"]).head(20))
packet = pd.concat(parts, ignore_index=True) if parts else d.head(0)
packet.insert(0, "reference_id", [f"prov-{i:04d}" for i in range(1, len(packet)+1)])
for c in ["coordinates", "reference_acquisition_date", "reference_source", "image_chip", "label", "confidence", "annotator", "reviewer", "review_status", "notes"]:
    packet[c] = ""
packet.to_csv(out / "stratified_candidate_sites.csv", index=False)
(out / "progress_tracker.csv").write_text("reference_id,label,confidence,annotator,reviewer,review_status,notes\n" + "\n".join(f"{x},,,,,pending," for x in packet.reference_id) + "\n")
(out / "README.md").write_text("""# Independent annotation-ready packet (unlabeled)\n\nThis packet is provisional sampling only. It contains no human labels, approvals, or mapper-derived ground truth. Reviewers must inspect independent imagery and complete `label` (sand/non-sand/uncertain), confidence, annotator, review_status, and notes. Keep diagnostic candidates separate from the representative validation sample; do not use this packet to tune forecasting models.\n\nStrata prioritize saturated 100% predictions, mixed predictions, low-sand candidates, and heterogeneous cases across both corridors. Record imagery date, source, full-cell footprint, registration checks, and reasons for uncertainty in the review record.\n""")
print(f"wrote {len(packet)} unlabeled candidates to {out}")
