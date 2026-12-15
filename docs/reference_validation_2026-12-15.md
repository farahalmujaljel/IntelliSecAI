# Reference validation continuation, 15 December 2026 (Batool's device)

This continues [reference_validation_2026-12-14.md](reference_validation_2026-12-14.md), which stays unchanged as the original record. All labels are technical labels from one annotator (Claude). None is human-approved, and no target is approved.

## 1. Repository and branch

- **Branch:** `work/reference-validation`, tracking `origin/work/reference-validation`.
- **Earlier commits:** `1af46ac` and `4fdc8c3`, on base `b249c3c`.
- **Merge `5bc0a7d`:** brings `origin/main` (`683ef12`, Farah's eight 15 December commits) into the branch. That adds the COG transport fix, readiness audit and annotation packet scripts. The only conflict was `docs/implementation_status.md`, resolved by keeping both checkpoints.
  - The branch's diff against `main` now contains additions only. Farah's integration assessment was concerned that merging would delete her newer scripts; that no longer applies.
  - Nothing was merged into `main` and nothing was force-pushed.
- **This session's commits:**
  - `4c1323e`: validation tooling
  - `60027b9`: random forest and change-skill metrics
  - the documentation commit that adds this file
- **Overlap with Farah:**
  - Her `scripts/validate_annotation_packet.py` and `scripts/evaluate_mapper_labels.py` are untouched. The new `check_human_review.py` and `evaluate_frozen_mappers.py` are supersets for the registered-cell package. Her validator accepts the same column names but not the label `unusable`.
  - Her `cog_target_qa.py` additions merged cleanly with mine. No archive job was started here.

## 2. Transfer package for Farah

| Item | Value |
|---|---|
| Package | `outputs/transfer/reference_validation_transfer_2026-12-15.tar.gz` |
| Package SHA-256 | `8e32d6d99a56922385bc32bee892b6ed259e7da6c489dbe24054b76341bcd4c3` (also in `.tar.gz.sha256`; rebuilt after the addendum) |
| Files | 138 (4,780,719 bytes unpacked; 1,735,185 bytes compressed) |
| Manifest | `outputs/transfer/reference_validation_transfer_2026-12-15.manifest.json` (also inside the archive as `transfer_manifest.json`) |
| Built from | `9f09f62` on `work/reference-validation` |

**Verification:** all 181 files of the 14 December manifest matched their size and SHA-256 before packing. The package was extracted to a scratch folder and verified again (128 of 128 match). A dry-run import against this checkout reported 128 identical files and no conflicts.

**Contents:**
- frozen mapper record and development features
- blind labels and freeze record
- registration, footprint, reference metadata and Sentinel-2 cell arrays for six sites
- site screen
- independent predictions and the new evaluation
- representativeness and sampling design
- human-review package (reviewer folder and sealed key)
- repeatability, temporal-reliability and coverage diagnostics
- draft figures

**Excluded (686 files), all Esri World Imagery exports:**
- `reference.png`, `registration.png` and `cells_*.png` for each site
- site-screen previews
- the 608 human-review chips

The World Imagery item is licensed under the Esri Master License Agreement, and its licence note says the layer "is not intended to be used to export tiles for offline". Labels derived from it may be shared. Each `reference.json` records the tile range and `tiles_sha256`, so Farah can rebuild the imagery and confirm it is identical:
1. Run `scripts/register_reference_site.py <segment>` (pass `--scene <id>` for s0039, as recorded in `sentinel.json`).
2. Run `scripts/blind_cell_sheet.py <segment>`.
3. Run `scripts/build_human_review_package.py`.

If Esri now serves newer imagery for a site, the tile checksum will differ and that site must be re-labelled. No credentials, CDSE/CDS files or staging files are included.

**On Farah's device:**

```bash
git fetch origin && git switch work/reference-validation
mkdir -p /tmp/rv && tar -xzf reference_validation_transfer_2026-12-15.tar.gz -C /tmp/rv
shasum -a 256 -c reference_validation_transfer_2026-12-15.tar.gz.sha256
.venv/bin/python scripts/artifact_transfer.py verify /tmp/rv/reference_validation_transfer_2026-12-15/transfer_manifest.json --root /tmp/rv/reference_validation_transfer_2026-12-15
.venv/bin/python scripts/artifact_transfer.py import /tmp/rv/reference_validation_transfer_2026-12-15/transfer_manifest.json --from /tmp/rv/reference_validation_transfer_2026-12-15 --to . --dry-run
.venv/bin/python scripts/artifact_transfer.py import /tmp/rv/reference_validation_transfer_2026-12-15/transfer_manifest.json --from /tmp/rv/reference_validation_transfer_2026-12-15 --to .
```

The import refuses to overwrite a local file that differs. `--keep-both` stages the incoming copy as `<name>.incoming`, and every import is logged to `outputs/transfer/import_log.jsonl`.

The sealed key `human_review/sealed/key.csv` is in the package. The coordinator must not pass it, or the `sites/*/blind_labels.csv` files, to reviewers.

## 3. Import checklist (from Farah's device)

Farah's assessment lists `outputs/review/reference_validation/primary_device_transfer_inventory.csv` (126 files with SHA-256) and `primary_device_transfer.tar.gz` (83 files). Neither is on this device or in Drive (searched 15 December).

| Needed | Source path on Farah's device | Use here |
|---|---|---|
| Transfer archive, its manifest and the 126-file inventory | `outputs/review/reference_validation/primary_device_transfer.{tar.gz,…}` | verify, then import with `artifact_transfer.py import --dry-run` first |
| Salwa s0010 packet | `outputs/review/sand_mapping_cross_corridor_followup/targeted_two_class_screen/ahsa_salwa-s0010/` | s0010 B03P01 review evidence (section 5) |
| s0020 and s0120 blind reviews | `…/fresh_assessment/` | add to the inventory; check they don't overlap the six sites |
| s0030 candidate packet (Salwa) | `…/ahsa_salwa-s0030/` | inventory only (Batha s0030 is a different site) |
| Batha landmark, sand-front and targeted two-class screens | `…/{batha_landmark_screen,sand_front_screen,targeted_two_class_screen}/reference_screen.json` | exclude those segments from the probability frame |
| Frozen logistic joblib and `run.json` | `…/exploratory_logistic/` | checksum against `frozen_mappers.json` coefficients |
| Annotations | `data/raw/annotations/` | provenance of the 18 development points |
| Earlier QA | `coverage_sensitivity.csv`, `complete_quarter_repeats.json` | compare with the new coverage and temporal diagnostics |
| 60 annotation anchors | `outputs/review/target_validation_provisional/annotation_ready/candidate_sites_georeferenced.csv` | `reference_representativeness.py --exclude-csv` |
| Finalized per-scene windows and runs | `data/interim/cog_archive/<corridor>/<quarter>/`, `outputs/satellite/cog_archive_review/_runs/<corridor>/<quarter>.json`, each `coverage.csv` | temporal reliability, illumination and coverage on 2022–2025 and Batha |

For each import:
1. Verify against the sender's manifest.
2. Run with `--dry-run` and resolve every conflict by hand.
3. Record the provenance in the import log.

Large scene windows (about 0.6 GB per corridor-year) should move only at a stable checkpoint, after the writers have stopped.

## 4. Human-review package (185 technical labels)

The package is at `outputs/review/reference_validation/human_review/` and was built by `scripts/build_human_review_package.py` (seed 20261215):
- **Cells:** all 608 candidate cells, not only the 185 with technical labels, shuffled and renamed `RV-0001`…`RV-0608`. The package doesn't reveal which cells the technical annotator found certain.
- **`reviewer/cells.csv` and `cells.geojson`:** per cell, the coordinates and footprint, reference date, sensor, resolution and reported accuracy, tile checksum, Sentinel-2 date and scene, registration shift, NCC and shift envelope.
- **`reviewer/review_sheet.csv`:** columns compatible with `docs/annotation_protocol.md`. Labels are sand, non-sand, uncertain or unusable, with confidence, surface type, unusable reason, annotator, reviewer, date and status.
- **`reviewer/review.html`:** a local page showing each chip (reference with cell and envelope, plus the Sentinel-2 view). It records labels and exports the sheet. Its labelling, navigation and export logic was tested in the in-app browser.
- **`reviewer/README.md`:** a copy of [human_review_protocol.md](human_review_protocol.md).
- **`chips/`:** imagery for local use only.
- **`sealed/key.csv`:** maps each `RV-` id to its technical cell.

`scripts/check_human_review.py` provides:
- `validate`: ids, allowed values, confidence and annotator present, unusable reason present, and no blinded columns
- `agree`: raw agreement and Cohen's kappa over all four labels and over cells both reviewers labelled sand or non-sand, per site, plus an adjudication sheet
- `finalize`: checks the adjudicator is not one of the two annotators, then writes checksummed final human labels
- `unseal`: refuses to run until the labels are final, then compares the human labels with the technical ones

No human label was created.

## 5. Salwa s0010 B03P01

This remains one technical non-sand label pending project approval, with 3.03 m fit RMSE, a 5.25 m independent roof-check residual and stable classification at all nine positions. It is not part of the 185-cell set or the review package. Its review evidence can be prepared only after the s0010 packet arrives (section 3).

## 6. Representativeness and sampling proposal

Source: `outputs/review/reference_validation/representativeness/representativeness.json`.

- **Sites and images:** 6 independent sites and 6 reference images. The 185 labelled cells come from 608 candidates; 70% of candidates were excluded as uncertain.
- **Class balance:** Salwa has 100 sand and 23 non-sand cells; Batha has 19 sand and 43 non-sand.
- **Dates:** the reference images cover January–June and October–December. There is none for July–September.
- **Surfaces present:** aeolian sand (77 cells), sand with sparse shrubs (42), gravel (53), built or paved (13).
- **Surfaces absent:** sabkha or salt flat, bright bare soil, rock, vegetation and mixed cells.
- **Spatial dependence:**
  - The sand label has an intra-site correlation of 0.58 (design effect 18, about 10 effective observations).
  - Brightness-gap errors have an intra-site correlation of 0.17 (design effect 6.0, about 31 effective observations).
- **Uncertain exclusion:** the excluded cells are not concentrated near the threshold. 32% of uncertain and 36% of certain cells lie within 0.02 of it. The exclusion does remove mixed cells and edges, so cell accuracy overstates pixel accuracy.
- **Selection bias:** sites were chosen for landmarks and dated coverage, so built surfaces are over-represented.

**Proposal** (`sampling_design.json` and `stage1_segments.csv`):
- **Frame:** 185 eligible segments (63 Salwa, 122 Batha) after removing all previously used segments.
- **Stage 1:** 30 segments per corridor, stratified by corridor × reference image date, with recorded inclusion probabilities.
- **Stage 2:** five cells per frozen-map class per segment.
- **Estimation:** weighted, with segments as clusters (`mheel.mapper_evaluation.weighted_accuracy`).
- **Size:** about 250 cells for a standard error near 0.03.

The stage-1 draw is provisional. It must be redrawn with `--exclude-csv` once Farah's 60 anchors are imported, so her targeted, non-random packet stays separate from the probability sample.

## 7. Additional reference-site availability

Of 386 screened segments, 191 had a dated footprint covering the buffer within three days of a catalogued scene (66 Salwa, 125 Batha):

| Corridor | Candidates by year (2021 / 22 / 23 / 24 / 25) | By quarter (Q1 / Q2 / Q3 / Q4) | Distinct reference images |
|---|---|---|---|
| Salwa | 14 / 4 / 0 / 27 / 21 | 0 / 12 / 34 / 20 | 7 |
| Batha | 7 / 0 / 37 / 42 / 39 | 66 / 28 / 5 / 26 | 13 |

Salwa Q3 (34 candidates) and Batha Q4 (26) are the clearest ways to fill the seasonal gap. No new site was registered or labelled in this session.

## 8. Frozen mapper evaluation workflow

`scripts/evaluate_frozen_mappers.py`:
- Refuses to run unless the mapper record matches SHA-256 `773a736d…00c1` and the labels match their freeze record.
- Applies the four mappers through the unchanged `score_frozen_mappers.predict`.
- Writes `mapper_evaluation/<labels>/{metrics.json, metrics_table.csv, cell_predictions.csv, brightness_gap_error_*}`.
- Reports confusion counts, accuracy, balanced accuracy, sand precision, recall and specificity, F1, IoU and Dice, by road, site and surface.
- Adds site-resampled intervals, leave-one-site-out results and intra-site correlation.
- `--labels human` reruns everything on the adjudicated human labels.
- A future candidate is evaluated with `--mappers <frozen json> --expect-sha <sha>`.

The 0.903 brightness-gap accuracy is a provisional diagnostic, not a paper result.

| Mapper | All (TP/FP/TN/FN; balanced acc.) | Salwa | Batha |
|---|---|---|---|
| Configured rule | 119/66/0/0; 0.500 | 100/23/0/0; 0.500 | 19/43/0/0; 0.500 |
| Brightness gap | 110/9/57/9; 0.894 | 91/9/14/9; 0.759 | 19/0/43/0; 1.000 |
| Red–SWIR2 | 83/43/23/36; 0.523 | 65/19/4/35; 0.412 | 18/24/19/1; 0.695 |
| Logistic | 62/11/55/57; 0.677 | 43/7/16/57; 0.563 | 19/4/39/0; 0.953 |

For the brightness gap, the site-resampled 95% intervals are 0.80–1.00 for accuracy, 0.72–1.00 for balanced accuracy and 0.49–1.00 for specificity. Six sites make these intervals indicative only.

## 9. Site-specific errors (descriptive, no tuning)

Every brightness-gap error lies within 0.065 of the 0.5051 threshold:

| Site | Error | Brightness of error cells | Correct cells, same class |
|---|---|---|---|
| s0129 | 9 grey-olive gravel cells called sand | 0.507–0.524 | 5 at 0.489–0.503 |
| s0143 | 9 sand cells with sparse shrubs missed | 0.442–0.503 | 33 at 0.505–0.557 |

NDVI and SWIR values are nearly identical between the error and correct cells. These surfaces overlap in brightness, and no threshold on this feature separates them. Any revision needs a separate development set and fresh sites; these labels are spent.

## 10. Temporal reliability (Salwa 2021, brightness gap)

Source: `outputs/review/target_validation_provisional/temporal_reliability/ahsa_salwa_2021/`.

- **Reported 31%:** reproduced exactly, as 143 of 459 absolute consecutive-quarter changes exceeding the pooled 90th percentile (4.55 pp) of the alternating half-split difference.
- **Alternative criteria:** dividing by √2 for full composites gives 38%. The segment-specific criterion gives 80%. The pooled 90th percentile is driven by a minority of noisy segments.
- **Early-versus-late half split:** median 1.38 pp, 90th percentile 8.9 pp. Part of the within-quarter difference is temporal ordering, not random noise.
- **Variance:** between-segment differences explain 96.7% of the variance. The median within-segment standard deviation is 2.3 pp.
- **Registration:** shifting a composite by one pixel (10 m) changes sand percent by a median of 0.08 pp (90th percentile 0.82 pp). Registration is not a material source of change.
- **Coverage:** common and full valid footprints give identical changes, because coverage is 100% everywhere.
- **Processing:** all 319 scenes use baseline 05.00, so no substitution is involved in 2021.
- **Threshold sensitivity:** about 4.1 pp of mapped sand per 0.01 of brightness (mean; median 2.2 pp).

## 11. Seasonal illumination

| Quarter (2021) | Mean scene solar zenith | Mean mapped sand | Median segment brightness |
|---|---|---|---|
| Q1 | 42.6° | 68.9% | 0.533 |
| Q2 | 19.2° | 74.8% | 0.548 |
| Q3 | 23.1° | 73.3% | 0.544 |
| Q4 | 43.5° | 66.6% | 0.530 |

**Supported:**
- Brightness and mapped sand are higher in the low-zenith quarters.
- Every brightness stratum shifts in the same direction from quarter to quarter.
- A uniform segment-wide brightness scaling reproduces 96% of the mean Q3→Q4 and Q1→Q2 changes, with correlation 0.93–0.95 across segments.
- Scene-level Spearman correlation between brightness and solar zenith is −0.26. View incidence varies by under 0.3° between quarters.

**Hypotheses, not established:**
- Sun–view geometry not corrected by L2A, or a seasonal surface change (moisture, dust), as the cause.
- Dark surfaces change more than bright ones (Q2→Q3: −4.3% versus −0.6%), which a simple multiplicative illumination model does not predict.

Separating these needs invariant surfaces and the 2022–2025 archive. No seasonal threshold adjustment was made.

## 12. Coverage-rule methodology

`scripts/coverage_rule_assessment.py`, for cutoffs from 0 to 0.99, reports:
- retained segment-quarters, and rejections by cause
- a variant that also requires every catalogued scene
- complete lag, issue and target forecast rows per corridor and split, with distinct segments and target quarters
- correlations between noise and coverage or observation density

**Run now:**
- **Coverage:** 765 Salwa segment-quarters, 2021Q1–2022Q1. All are fully observed, so every cutoff keeps all 765 and gives 459 train-period forecast rows.
- **Requiring every catalogued scene:** removes 2022Q1, leaving 306 rows. The local 2022Q1 is the pre-fix partial run; Farah's rerun is authoritative.
- **Noise:** correlation with valid observations −0.14, with scene count −0.20.

**Candidate criteria, for the supervisors to decide:**
- valid coverage ≥ 0.8 of buffer pixels, and at least 4 validated scenes, so a half-split noise estimate exists
- report the strict variant that requires every catalogued scene as a sensitivity analysis

## 13. Forecasting readiness

Already present and verified on fixtures:
- persistence and seasonal naïve
- linear regression
- XGBoost with and without weather (the weather ablation)
- validation-MAE model selection with training-only preprocessing (imputer and scaler fitted on training rows)
- leave-one-corridor-out folds with the 2021–2023 / 2024 / 2025 target-year roles
- matched-subset metrics, saved models, and verification by reload

Added this session:
- `random_forest_weather`: seeded, two settings, selected on validation
- `temporal_skill.csv`: MAE skill against persistence, change R², within-segment R², large-change direction accuracy, pooled and by target season, on rows every model predicted, recomputed by `verify_saved_experiment.py`

**Fixture run:** 144 predictions verified, 96 reproduced from the reloaded models, 66 metric rows recomputed. The fixture has no observed change, so its change metrics are degenerate by design. On the fixture, random forest is far worse than linear regression when transferred to the held-out corridor (MAE 27.6 versus 0.0), as expected from trees that cannot extrapolate beyond the training range.

**Not done:**
- SHAP (the package is not installed; permutation importance on held-out rows is the planned substitute)
- residual plots by season
- a future-forecast export

No real-data forecasting was run: there are no approved targets.

## 14. IEEE material

- **Draft text:** [paper_validation_methods_draft.md](paper_validation_methods_draft.md)
- **Figures** (PNG at 300 dpi and PDF, labelled provisional; both use only Sentinel-2 values and label tables, no basemap imagery):
  - `outputs/review/reference_validation/paper_figures/fig_v1_site_accuracy.{png,pdf}`
  - `outputs/review/reference_validation/paper_figures/fig_v2_salwa_2021_seasonality.{png,pdf}`

## 15. Tests

68 tests pass. That includes new tests for transfer, human review, mapper evaluation, the weighted estimator, temporal skill, and the coverage and shift helpers. `git diff --check` is clean.

## 16. Decisions that need the project

1. Approve or reject the 185 technical labels through two-reviewer human review. Separately, approve or reject s0010 B03P01.
2. Choose the mapper. The brightness gap beats the configured rule on these labels, but it confuses Salwa gravel with shrub-dotted sand, and its quarterly signal is mostly a seasonal brightness shift.
3. Decide whether a quarterly target from a fixed brightness threshold is acceptable at all. The alternatives each need development evidence and fresh evaluation:
   - a seasonally robust feature or target (for example a Sun-geometry-normalised reflectance or a ratio feature)
   - an annual target
   - target change measured against same-season history
4. Set the minimum valid-coverage rule (section 12).
5. Confirm whether Esri-derived imagery may be shared between team devices, or obtain the World Imagery (for Export) layer.
6. Authorise the stage-2 sampling and its human labelling once stage 1 is redrawn.

## 17. Commands for when the inputs arrive

```bash
# Farah's finalized windows and coverage imported (section 3):
.venv/bin/python scripts/temporal_reliability.py --corridor ahsa_salwa
.venv/bin/python scripts/temporal_reliability.py --corridor batha_haradh
.venv/bin/python scripts/coverage_rule_assessment.py --repeatability outputs/review/target_validation_provisional/temporal_reliability/<run>/segment_quarter.csv

# 60 anchors imported: redraw stage 1 once, without changing the seed
.venv/bin/python scripts/reference_representativeness.py --exclude-csv outputs/review/target_validation_provisional/annotation_ready/candidate_sites_georeferenced.csv

# Human review returned:
.venv/bin/python scripts/check_human_review.py validate review_sheet_<A>.csv --complete
.venv/bin/python scripts/check_human_review.py agree review_sheet_<A>.csv review_sheet_<B>.csv
.venv/bin/python scripts/check_human_review.py finalize outputs/review/reference_validation/human_review/results/adjudication_sheet.csv
.venv/bin/python scripts/check_human_review.py unseal
.venv/bin/python scripts/evaluate_frozen_mappers.py --labels human
.venv/bin/python scripts/paper_validation_figures.py

# Approved targets and frozen splits (the order of the existing runbook):
.venv/bin/mheel build-targets && .venv/bin/mheel build-panel && .venv/bin/mheel validate-panel && .venv/bin/mheel split
.venv/bin/mheel research-experiment
.venv/bin/python scripts/verify_saved_experiment.py outputs/research data/processed/panel.csv outputs/splits/loco_manifest.csv
```

## Addendum: the 181-manifest package requested by Farah's device

Farah's device asked for the 181 artifacts of `outputs/review/reference_validation/artifact_manifest.json` as a package.

| Item | Value |
|---|---|
| Package | `outputs/transfer/reference_validation_181_2026-12-15.tar.gz` |
| SHA-256 | `6b111fe096ad5bb6484af1c5339b9ea2ef02e59ab3d05d3cad5aa46ef138501b` (also in `.tar.gz.sha256`) |
| Files | 116 (1,918,175 bytes unpacked; 1,170,777 bytes compressed) |
| Manifest | `outputs/transfer/reference_validation_181_2026-12-15.manifest.json`, also inside the archive as `transfer_manifest.json` |
| Built from | `f366c77` on `work/reference-validation` |

**How the 181 files are handled:**
- **Packed (103):** these match their original SHA-256 values. They include:
  - the frozen mapper record, with brightness minimum 0.505116656422615 (reported elsewhere as 0.50512)
  - development features
  - the label freeze record and the six sites' `blind_labels.csv` (185 technical labels)
  - registration, footprint, reference metadata and Sentinel-2 arrays
  - the site screen
  - the independent predictions and metrics
  - the repeatability diagnostics
- **Excluded (78, 35.1 MB):** the Esri World Imagery exports:
  - `reference.png`, `registration.png` and `cells_1–4/all.png` for each site
  - the 36 site-screen previews

  Each is listed in the manifest's `excluded` section with path, size and SHA-256. The Esri licence note for the World Imagery layer says it "is not intended to be used to export tiles for offline". The images can be rebuilt on the receiving device (see `REPRODUCE.md`) and checked against `tiles_sha256` and the excluded checksums. They will be packed if the project confirms that sharing them between team devices is permitted, or after re-export from the World Imagery (for Export) layer.
- **Added (13):**
  - `preregistration_evidence.json`
  - `REPRODUCE.md`
  - six licence-safe `sites/*/s2_cells.png` maps (candidate cells and technical labels on the Sentinel-2 values, in place of the overlays)
  - the five files of `mapper_evaluation/technical/`

**Pre-registration evidence** (`scripts/preregistration_evidence.py`, which modifies no frozen file):
- The threshold is reproduced exactly from the 18 development points alone: Salwa s0050 and Batha s0154, 12 sand and 6 non-sand.
- The development input matches its recorded SHA-256.
- All six label files match the freeze record.
- The scores cite the frozen record's SHA-256.
- File times order the mapper freeze (18:17 UTC) before the label freeze (18:48) and the predictions (18:49) on 14 December.

The file times are local evidence only. The reproducible evidence is the checksum chain together with the threshold's derivation from development data.

**On Farah's device:**

```bash
shasum -a 256 -c reference_validation_181_2026-12-15.tar.gz.sha256
mkdir -p /tmp/rv181 && tar -xzf reference_validation_181_2026-12-15.tar.gz -C /tmp/rv181
.venv/bin/python scripts/artifact_transfer.py verify /tmp/rv181/reference_validation_181_2026-12-15/transfer_manifest.json --root /tmp/rv181/reference_validation_181_2026-12-15
.venv/bin/python scripts/artifact_transfer.py import /tmp/rv181/reference_validation_181_2026-12-15/transfer_manifest.json --from /tmp/rv181/reference_validation_181_2026-12-15 --to . --dry-run
```

`scripts/artifact_transfer.py` comes from this branch. If the branch is not checked out, verify with `shasum -a 256` against the manifest's `files` list.

**Farah's 126-file inventory:** `artifact_transfer.py` now reads CSV inventories with path, size and SHA-256 columns, so her `primary_device_transfer_inventory.csv` can drive `verify` and `import --dry-run` directly here.

**Human-review workflow dry run:**
- The whole chain (`validate`, `agree`, `finalize`, `unseal`) ran on clearly synthetic sheets (annotators `SYNTHETIC-A/B/C`, random labels) in a scratch copy of the package. The real package has no `results/` folder and no human label.
- The dry run fixed two bugs: `unseal` did not recognise the technical spelling `non_sand`, and `agree` crashed when given the same sheet twice. It now refuses that, as it refuses two sheets by the same annotator.
- A CLI round-trip test was added. 70 tests pass.

**Merge concern:** Farah's device reviewed only `1af46ac` and `4fdc8c3`. Merge commit `5bc0a7d` already brings `origin/main` into this branch, so the branch's diff against `main` deletes no file. That commit and the later ones are local until the branch is pushed. The frozen mapper and its labels are unchanged.

## Addendum 2: fixed surfaces through 2021, and the primary-device package

**Primary-device package not received.** `primary_device_transfer.tar.gz` (83 files) was searched for on 15 December and is not on this Mac, in Google Drive or on GitHub. Farah's integration branch has not been pushed either. Once the archive and its manifest arrive:
1. Run `shasum -a 256 -c`.
2. Run `scripts/artifact_transfer.py verify` and then `import --dry-run`. The tool reads CSV inventories directly.

**The full package was rebuilt** (section 2). It now has 138 files and adds this section's outputs, the pre-registration evidence and the Sentinel-2 cell maps.

**Fixed surfaces** (`scripts/stable_surface_illumination.py`; outputs in `temporal_reliability/stable_surfaces_salwa_2021/`). Two registered sites lie in Salwa buffers covered by the 2021 scene windows. Their technically labelled cells were followed through 65 scenes:

| Site and surface | Cells | Q2/Q1 | Q4/Q3 | Spearman with solar zenith | Cells crossing 0.5051 between quarters |
|---|---|---|---|---|---|
| s0143 paved or roofed yard | 6 | +11.1% | −5.8% | −0.80 | 0 (brightness about 0.33) |
| s0129 gravel | 14 | +1.9% | −1.6% | −0.29 | 2 |
| s0129 sand | 15 | +1.7% | −1.6% | −0.32 | 1 |
| s0143 sand with sparse shrubs | 42 | +0.9% | −0.3% | +0.02 | 20 |
| s0143 gravel | 3 | −9.3% | −8.6% | −0.06 | 0 |

**Reading:**
- A fixed paved yard tracks solar zenith closely.
- Gravel and sand at s0129 shift together by about 2%.
- At s0143, half the sand cells change class between quarters although their brightness hardly changes, because they sit on the threshold.
- The three s0143 gravel cells darken through the year, which suggests a real surface change there.

This supports the earlier reading: the quarter-to-quarter signal mixes a scene-wide, Sun-related brightness effect with threshold flipping. It does not prove the cause.

**Caveats:**
- The surfaces were identified on 2024–2025 imagery, and the yard may have differed in 2021.
- The cells are evaluation cells. They are used here only to describe brightness, never to fit a correction.
