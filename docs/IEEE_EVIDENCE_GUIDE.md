# IEEE manuscript evidence guide

This guide separates the frozen preliminary evidence from deferred final-protocol work.

## Results files

| Manuscript content | Authoritative file | Status |
|---|---|---|
| Complete model comparison | `outputs/paper_2027/manuscript_evidence/tables/model_comparison_complete.csv` | Ready |
| Dataset counts and distribution | `outputs/paper_2027/manuscript_evidence/data_summary/dataset_summary.csv` | Ready |
| Feature dictionary | `outputs/paper_2027/manuscript_evidence/data_summary/feature_dictionary.csv` | Ready |
| Validation predictions | `outputs/paper_2027/manuscript_evidence/validation/validation_predictions.csv` | Ready |
| Chronological CV | `outputs/paper_2027/manuscript_evidence/validation/expanding_window_cv.csv` | Supplementary |
| Coefficients and importance | `outputs/paper_2027/manuscript_evidence/validation/coefficients_and_importance.csv` | Supplementary |
| Claim traceability | `outputs/paper_2027/manuscript_evidence/CLAIM_EVIDENCE_MATRIX.csv` | Ready |
| Reproducibility | `outputs/paper_2027/manuscript_evidence/reproducibility/RESEARCH_CHECKPOINT.json` and `ARTIFACT_MANIFEST.json` | Ready |

Headline result: seasonal-satellite OLS, MAE 3.63 pp, RMSE 5.52 pp, R² 0.943,
n=113. Label it **Salwa-only, provisional-target, development validation**.

## IEEE figure plan

| Figure | Required content | Current artifact/status |
|---|---|---|
| 1 | Study area and corridors | `figures/fig01_study_area.pdf` and `.svg`; available |
| 2 | Road segmentation and 200 m buffer | Geometry available; dedicated export pending |
| 3 | Overall methodology | Pending; no frozen diagram |
| 4 | Sentinel-2 preprocessing workflow | Pending; no frozen diagram |
| 5 | Temporal alignment and split | Pending; source data available |
| 6 | Model comparison plot | Pending; derive from `model_comparison_complete.csv` |
| 7 | Actual versus predicted | Pending; derive from `validation_predictions.csv` |
| 8 | Residual distribution | Pending; derive from saved predictions |
| 9 | Feature ablation | Pending; derive from model comparison table |
| 10 | Feature importance and coefficients | Pending; derive from `coefficients_and_importance.csv` |
| 11 | Chronological cross-validation | Pending; derive from `expanding_window_cv.csv` |
| 12 | Provisional spatial forecast map | Not supported; do not include |

Final IEEE plots should be exported as publication-resolution PDF/SVG and PNG,
with consistent units, fonts, numbering, and captions that state the Salwa-only
provisional development cohort.

## Required scientific disclosure

State that the targets are provisional satellite-derived estimates; independent
human validation is incomplete; illumination and processing substitutions may
affect mapped coverage; validation is limited to 2023 Q1; no sealed 2025 test
was completed; and the study does not demonstrate road obstruction or accident
prediction. Do not describe these metrics as independently validated operational
forecasting. Batha eligibility, full archive completion, independent validation,
2024 validation, sealed 2025 testing, spatial generalization, risk classification,
and dashboard integration are second-semester tasks.
