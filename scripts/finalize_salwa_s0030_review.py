"""Record the prediction-blind technical review of the ten s0030 cells."""
from __future__ import annotations

from pathlib import Path

from mheel.io import read_csv, write_csv, write_json


PATH = Path("outputs/review/salwa_s0030_independent_candidate/blind_review.csv")

# Labels use only the dated WV02 cell panels and the precomputed registration
# residual. No s0030 classifier prediction was generated or opened first.
DECISIONS = {
    "B01P01": ("uncertain", "", "Bare disturbed surface without diagnostic dune/ripple morphology.", "medium", "no"),
    "B01P02": ("uncertain", "", "Mixed shrub, gravel and bare soil; a one-cell shift changes the mixture.", "low", "yes"),
    "B02P01": ("uncertain", "", "Uniform bright bare ground but no diagnostic sand morphology.", "medium", "no"),
    "B02P02": ("uncertain", "", "Mixed vegetation and gravelly soil; alignment residual changes composition.", "low", "yes"),
    "B03P01": ("uncertain", "", "Smooth bare surface without a defensible sand/non-sand diagnostic feature.", "medium", "no"),
    "B03P02": ("uncertain", "", "Sparse shrubs mixed with bright bare ground; boundary is alignment-sensitive.", "low", "yes"),
    "B04P01": ("uncertain", "", "Disturbed bright and dark bare patches; class changes within the residual radius.", "low", "yes"),
    "B04P02": ("uncertain", "", "Track, gravel and sparse vegetation mixture within one cell.", "low", "yes"),
    "B05P01": ("non_sand", "other_non_sand", "Dark coherent gravel/outcrop patch remains non-sandy across the residual radius.", "high", "no"),
    "B05P02": ("uncertain", "", "Vegetation/gravel mosaic with no single dominant cover under a one-cell shift.", "low", "yes"),
}


def main() -> None:
    rows = read_csv(PATH)
    for row in rows:
        suffix = row["sample_id"].split("-")[-1]
        label, subtype, reason, confidence, sensitive = DECISIONS[suffix]
        row.update({
            "reference_label": label,
            "non_sand_subtype": subtype,
            "label_justification": reason,
            "confidence": confidence,
            "reviewer": "Codex technical imagery review",
            "approval_status": "technical_review_complete_pending_independent_human_approval",
            "registration_status": "seven_landmarks_rmse_5.35m_max_10m",
            "alignment_sensitive": sensitive,
            "evidence_type": "independent_WV02_imagery_technical_interpretation",
        })
    fields = list(dict.fromkeys(field for row in rows for field in row))
    write_csv(PATH, rows, fields)
    counts = {label: sum(row["reference_label"] == label for row in rows)
              for label in ("sand", "non_sand", "uncertain")}
    write_json(PATH.parent / "review_status.json", {
        "sample_count": len(rows), "label_counts": counts,
        "footprint_covered": len(rows), "alignment_sensitive_count": sum(row["alignment_sensitive"] == "yes" for row in rows),
        "review_basis": "WV02 2024-08-28 full 10 m cells after registration to Sentinel-2 2024-08-29",
        "site_point_predictions_viewed_before_labels": False,
        "classifier_scoring_eligible": counts["sand"] > 0 and counts["non_sand"] > 0,
        "classifier_scoring_status": "blocked_missing_confirmed_sand_class",
        "scientific_approval": "pending_independent_human_review",
    })
    print(counts)


if __name__ == "__main__":
    main()
