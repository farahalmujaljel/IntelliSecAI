# MHEEL implementation status

## Live resume checkpoint — 15 December 2026

The public-COG archive writers are running with Salwa `--workers 6` and Batha
`--workers 3`, both with `--accept-other-processing`.
The transport path disables GDAL multipart range requests and uses exponential
backoff for failed COG reads; this was required because the direct Earth Search
S3 route intermittently returned opaque `Read failed` errors under multirange
requests. Salwa 2021Q1–Q4 are now complete (612/612 segment-quarters, with no
failed scenes). Salwa 2022Q1 currently has 125 complete and 28 partial
segment-quarters (one persistent failed scene); 2022Q2 is complete (153/153);
2022Q3 has 114 complete and 39 partial (two failed scenes); and 2022Q4 has 125
complete and 28 partial (one failed scene). Salwa 2023Q1 is complete and 2023Q2
is currently partial in the
current run summary (153/153). All successful scene shards are checksum-verified
and reused on resume. Batha 2021Q1 processing is active under a separate
three-worker writer; Batha 2021Q1 is currently partial (0 complete, 261
partial). The latest QA covers 1,224 Salwa segment-quarters:
923 are exactly 100% sand and 1,094 are at least 95% under the unapproved
provisional rule; median disjoint-half noise is 0.0 percentage points (p90
0.175), while median quarter change is 0.0 points (p90 0.760). All 2022
quarters currently rely on flagged processing substitutions. These saturation
diagnostics reinforce that the mapper is not ready for approval.

The 60 annotation candidates now have deterministic WGS84 representative
coordinates joined from `data/processed/geometry.gpkg`'s
`weather_request_points` layer. GIS exports are in
`outputs/review/target_validation_provisional/annotation_ready/` (GeoJSON and
KML; QGIS can save the GeoJSON as GeoPackage). The s0151 weather investigation
confirmed a persistent non-finite ERA5-Land response at its mapped 24.8,50.8
cell; this is not an ID or join mismatch. No neighboring values were used.

Detailed provisional diagnostics are in
`outputs/review/target_validation_provisional/detailed_diagnostics/`, with mean
sand cover 98.137%, 923/1,224 observations at exactly 100%, and mean rule pass
rates of 98.14% for NDVI and 100% for both SWIR and brightness. This indicates
threshold saturation in the current rule but does not establish class validity.
The unlabeled stratified review packet is in
`outputs/review/target_validation_provisional/annotation_ready/`; substitution
provenance is in
`outputs/review/target_validation_provisional/cog_processing_substitution_audit.csv`.
## Reference validation, 16 December 2026 (branch work/reference-validation)

Record: [reference_validation_2026-12-16.md](reference_validation_2026-12-16.md).
- **Human review:** a reviewer-only bundle is ready (`outputs/transfer/human_review_reviewer_bundle_2026-12-16.zip`). Reviewers view the dated imagery online; it is byte-identical to the registered capture at all six sites. Labelling still needs written confirmation of reviewer access. Human labels: 0. Approved labels: 0.
- **Illumination candidates:** frozen on development points only (`candidates_v0.json`, SHA-256 `41b24974…891d`) and tested on 30 Salwa development segments for 2021.
  - The BRDF c-factor and road normalisation fail.
  - The red-blue index reduces the seasonal swing from 7.5 to 4.3 pp but needs its own development labels and a fresh evaluation.
- **2025:** two of the six evaluation sites, and 14 of the 60 drawn sample segments, are dated 2025. They are proposed as confirmatory only.
- **Coverage:** in Salwa 2021 the segment, pixel and strict readings of the candidate rule all pass every segment-quarter, with a median of 16–18 valid observations per pixel. The readings can't be told apart until partial quarters arrive.
- **Approvals:** approved targets 0, eligible forecast rows 0.

## Reference validation continuation (15 December 2026, branch work/reference-validation)

Record: [reference_validation_2026-12-15.md](reference_validation_2026-12-15.md).
- **Package for Farah:** `outputs/transfer/reference_validation_transfer_2026-12-15.tar.gz`, 128 files, SHA-256 `a39fc534…487b`. Esri imagery is excluded.
- **Human review:** a blinded package of 608 cells is ready. There are still 0 human labels and 0 approved labels.
- **Reference set:** 185 technical labels from 6 independent sites; errors give about 31 effective observations.
- **Seasonality:** a uniform seasonal brightness shift reproduces 96% of the Salwa 2021 Q3→Q4 change in mapped sand.
- **Approvals:** approved targets 0, eligible forecast rows 0.

## Reference validation checkpoint (14 December 2026, branch work/reference-validation)

Full record: [reference_validation_2026-12-14.md](reference_validation_2026-12-14.md). Technical labels only; nothing approved.

| Implementation step | Change since the prior checkpoint | Evidence and next dependency |
|---|---|---|
| Registered reference labels | Six new dated, registered sites (Batha s0030, s0065, s0236; Salwa s0039, s0129, s0143): 119 sand and 66 non-sand technical labels, 423 uncertain, frozen 2026-12-14T18:48:37Z. s0010 B03P01 unchanged. | `outputs/review/reference_validation/blind_labels_freeze.json`. Human approval pending. |
| Mapper validation and approval | Saturation and the 6/6 development false sand reproduced; cause is thresholds far below desert brightness. On the frozen labels the existing rule scores 119/66/0/0 (tp/fp/tn/fn) and the pre-registered brightness-gap rule 110/9/57/9. | `independent_metrics.json`, `mapper_diagnostics/`. Mapper decision pending. |
| Minimum valid coverage | Salwa 2021: all 612 segment-quarters fully observed; cutoffs indistinguishable. | `cog_repeatability_*`. Decision pending. |
| Repeatability | Brightness gap: half difference p90 4.55 pp, quarter change median 2.08 pp, 31% of changes above noise. | Needs Batha and 2022–2025 composites. |

## Public-COG composite checkpoint (14 December 2026, Batool's Mac)

A new command, `mheel satellite-cog-archive`, builds the same quarterly composites as the bounded CDSE runner. It reads only the 200 m buffer windows of each catalogued L2A product from the public Earth Search COG mirror instead of downloading whole products, so it needs no credentials. It uses the same segment grid, SCL classes 4–7, BOA scaling and per-pixel median. On Salwa s0001 2021Q1 the result is bit-identical to the finalized CDSE composite: all 29 scenes, all 3,974 pixels and all three bands match exactly. Its measured rate is about 7–8 scenes per minute, roughly 7 hours for the 3,215 catalogued scenes of both roads.

Each CDSE catalogue scene is matched to the exact ESA product (`s2:product_uri`). For 2022–2023, CDSE serves ESA's 2024 reprocessing (baseline 05.10), while the mirror holds only the original processing (05.09, or 03.01 before 25 January 2022) of the same acquisitions. With `--accept-other-processing` those originals are used and flagged per scene (`processing_match: other_processing`) and per segment-quarter (`processing_substitutions` in `coverage.csv`). The team chose this route on 14 December. A CDSE spot check of a few 2022/2023 scenes is still needed to measure the difference.

| Implementation step | Change since the prior checkpoint | Evidence and next dependency |
|---|---|---|
| Quarterly composites | Salwa 2021Q1–Q4 complete from public COGs: 612/612 segment-quarters, 0 failed scenes. Salwa 2022Q1 needs a rerun (fix below). Salwa 2022Q2 is partly read. Batha not started. | `outputs/satellite/cog_archive_review/` and `_runs/`. Resume with the command below; saved windows are reused. |
| Registered reference labels | No change. | Human review gate. |
| Mapper validation and approval | No change. | Needs both reference classes. |
| Minimum valid coverage | Every Salwa 2021 segment-quarter is 100% observed, so 50–95% cutoffs all keep 459/459 (Q1–Q3). | `outputs/review/target_validation_provisional/cog_repeatability/summary.json`. |
| Approved quarterly percentages | 0. | Mapper and coverage decisions. |
| Repeatability | Salwa 2021Q1–Q3, unapproved default rule: mean 98.1% sand; disjoint-half difference median 0.0 pp (p90 0.13 pp); quarter change median 0.0 pp (p90 0.43 pp); 18% of changes exceed the half-difference p90. The target is close to saturated. | `scripts/cog_target_qa.py`. Rerun after the archive completes. |
| Real panel with frozen splits | 0 rows. | Needs `data/processed/weather_archive.csv` on the running machine plus the approvals. |

Resume on any machine (no credentials; about 7 hours; reruns 2022Q1 automatically because its failed scenes have no saved window):

```bash
.venv/bin/mheel --config configs/paper_2027.json satellite-archive-inventory
.venv/bin/mheel --config configs/paper_2027.json satellite-cog-archive all --workers 10 --accept-other-processing
.venv/bin/python scripts/cog_target_qa.py
.venv/bin/mheel --config configs/paper_2027.json paper-audit
```

Fixes made during the run: the legacy mirror stores harmonised DN (offset already subtracted, `earthsearch:boa_offset_applied`), and pre-04.00 originals have no offset. One January 2022 item points to requester-pays JP2 files and is treated as unavailable. Per-scene windows are kept under `data/interim/cog_archive/` (about 1 MB per scene) for the repeatability analysis.

## IEEE execution checkpoint

The next Batha Q4 checkpoint verifies six crop pairs. The current writer retains the lock and advanced to the November 8 T39QTG product. Its staged file grew from roughly 9 MB to 58 MB during the check. The seven older failed products remain in the current ledger. Their recovery pass and predecessor handoffs have not started. See `outputs/satellite/bounded_archive_review/batha_haradh-s0001/2021Q4/scene_audit.json`.

The [s0010 project review packet](s0010_reference_review.md) preserves the one technical non-sand label and nine uncertain cells. Six more unused sites were screened and five have reference dates within two days of a Sentinel match. Batha s0059's full reference export shows dune interiors on the north side, a straight highway, and faint tracks. The export lacks a distinctive fixed feature suitable for an along-road tie. The Sentinel transfer was deferred and the site remains a sand lead. See `outputs/review/sand_mapping_cross_corridor_followup/sand_front_screen/reference_screen.json`. Mapper approval, coverage approval, approved percentages, repeatability support beyond Salwa, and real fold eligibility are unchanged from the seven-step ledger below.

| Implementation step | Change since the prior checkpoint | Evidence and next dependency |
|---|---|---|
| Quarterly composites | Batha s0001 Q4 advanced to 5/31 crops. Three Salwa composites remain finalized. | Batha `scene_audit.json` and the Salwa `final_verification.json`. The seven interrupted products remain queued for recovery after the active pass. |
| Registered reference labels | s0010 B08 recovered and its exact crop validated. The review records one technical non-sand label and nine uncertain cells. | s0010 `two_dimensional_fit.json`, `cell_shift_footprints.png`, and `final_blind_review.csv`. Orchard cell B03P01 is stable under the one-pixel stress test. Project review remains pending. |
| Mapper validation and approval | No two-class scoring set yet. | s0010 final blind review plus the saved s0020, s0120, and Batha packets. Confirmed sand and Batha assessment evidence remain missing. |
| Minimum valid coverage | No decision change. | `outputs/review/target_validation_provisional/coverage_sensitivity.csv`. Available complete pilot products cannot distinguish the candidate cutoffs. |
| Approved quarterly percentages | Zero approved records. | `outputs/paper_2027/resume_status.json`. Mapper and coverage decisions remain pending. |
| Repeatability | Existing Salwa Q1–Q3 diagnostics preserved. | `outputs/review/target_validation_provisional/complete_quarter_repeats.json`. Batha requires its completed lag, issue, and target quarters. |
| Real panel with frozen splits | Audit refreshed, with zero train, validation, or test rows in either fold. | `outputs/paper_2027/segment_quarter_audit.csv` and `archive_quarter_bundles.csv`. The real manifest and experiment await approved consecutive observations. |

Batha Q4 recovery reconciliation: four crop pairs verify. The current ledger records six failed B04 transfers and one failed B08 transfer, each with three interrupted body attempts and no recorded HTTP error status. The October 14 T39QTG B08 failure retains a 119,547,124-byte B04 asset. Partial byte counts for the failed attempts were discarded by the original downloader. The current November 3 transfer is progressing under its lock. The recovery run is queued after the existing archive jobs release their writer boundary. The downloader now records per-attempt byte counts, expected content length, HTTP status where available, and exception type for future interrupted bodies. Existing range probes do not establish safe same-object resume, so recovery uses verified complete assets and the existing bounded full-object retry.

Salwa s0010 retains its 112,934,938-byte B04 asset. The B08 recovery is in progress. Its blind review awaits a validated crop. The archived candidate provenance and original labels remain the review inputs.

Salwa s0001 2021Q3 is finalized. The verifier reconciled all 33 catalogue IDs, checksummed crop pairs, published sources, and 3,974 valid raster pixels. See `outputs/satellite/bounded_archive_review/ahsa_salwa-s0001/2021Q3/final_verification.json`. The follow-on recomputed Q2 to Q3 as +0.201 pp on all 3,974 common buffer pixels. Disjoint halves differed by +0.050 pp in Q2 and +0.025 pp in Q3. These provisional mapper diagnostics remain in `outputs/review/target_validation_provisional/complete_quarter_repeats.json`. Batha s0001 Q4 resumed from 2/31 and reached the October 9 asset transfer.

### Fresh reference checkpoint

The targeted two-class screen selected six previously unused chainage sites before opening imagery. Four had reference dates within two days of a Sentinel acquisition. Salwa s0010 shows a paved junction, compound roof and vegetated interiors suitable for a non-sand search. Salwa s0041 and Batha s0075 and s0235 show possible sand, but the screened tiles lack clearly identifiable fixed two-axis ties. Bright bare soil remains substrate-ambiguous. The tile screen confers no cell labels. See `outputs/review/sand_mapping_cross_corridor_followup/targeted_two_class_screen/reference_screen.json`. Batha Q4 progressed from two to three validated crops and the next October 9 product was transferring. Batha Q3 and Q2 remain queued behind complete Q4 publication.

Salwa s0120's exact 2024-09-25 Sentinel crop validated and the dated reference polygon covers ten nominal cells. The road-profile diagnostic gives 5.35 m RMSE and 10 m maximum discrepancy. The visible compound and access track offer possible two-axis checks. Independent residuals and shift stability remain unverified. The prediction-blind cell review yielded ten uncertain labels and zero scoring admissions. See `outputs/review/sand_mapping_cross_corridor_followup/fresh_assessment/ahsa_salwa-s0120/blind_review.csv`.

The Salwa s0020 full-cell review used the fitted position and eight Cartesian shifts with offsets of -10, 0, or +10 m per axis. All ten neighborhoods remain within the dated footprint. Nine cells are mixed or substrate-ambiguous. B05P02 shows greenhouse or dense vegetation at all nine positions and remains a non-sand candidate pending independent alignment verification. See `cell_shift_footprints.png` and `cell_shift_review.csv` in the s0020 packet.

Batha s0254 has eight dated nominal footprint passes. The merge is visible in both images, but the overlay did not establish independent point correspondences distributed across both axes. Cross-road checks show 12.54 m RMSE and 30 m maximum discrepancy. Zero cells qualify for scoring.

The exact s0020 Sentinel crop has validated. The nominal overlay shows the southwest access and northeast greenhouse enclosure in both images. Road cross-sections agree on the sampled raster rows. The cross-section result does not measure along-road error. The blind review records ten uncertain cells and zero accepted labels pending a quantitative two-dimensional landmark and shift check. The per-cell evidence is under `outputs/review/sand_mapping_cross_corridor_followup/fresh_assessment/ahsa_salwa-s0020/blind_review.csv`.

The Salwa Q3 writer advanced to 26 checksum-verified crops out of 33. The published partial raster still represents 14 scenes. Batha Q4 remains at 2/31. Batha s0254 reference acquisition resumed with the exact 2025-02-27 Sentinel scene. The reference export crosses dated footprint boundaries and needs per-cell verification.

The Salwa s0020 WorldView-2 export is 1,600 × 900 pixels with a saved WGS84 extent and a matching image checksum. The 2024-08-28 provider polygon contains all ten nominal 10 m cells. This footprint check uses the nominal UTM grid. Registration and residual sensitivity still require the exact 2024-08-29 Sentinel crop.

Reference-side landmarks for s0020 were identified before opening any classifier outputs. Approximate image coordinates from the upper-left are (233, 515) for the southwest paved access where it joins the main road, (251, 676) for the paved bend near the compound, and (1543, 335) for the northeast access near the road. The northeast greenhouse enclosure near (1326, 258) is a candidate independent check feature if it can be resolved in Sentinel. These are reference-side candidates only. Match distinct features on the exact crop before estimating a displacement or labeling cells.

| Stage | Verified state | Outstanding dependency |
|---|---|---|
| Satellite archive | Paper audit covers 8,280 keys. Salwa s0001 Q1 and Q2 are complete. Q3 resumed from 18/33 verified crop pairs. Batha s0001 Q4 has 2/31. | Reconcile the running Salwa batch against all 33 scene IDs before resuming Batha and predecessor quarters. |
| Reference and mapping | Salwa s0030 technical review has zero sand, one non-sand, and nine uncertain cells. | Fresh disjoint sites with dated, registered evidence from both classes and independent review. |
| Coverage and temporal QA | Pilot sensitivity cannot separate candidate coverage rules. The 14-scene Q3 diagnostic used a shared 3,974-pixel footprint and remains partial. | Evaluate independently constructed repeats on complete quarters and obtain the coverage decision. |
| Weather | 3,040/3,060 Salwa and 5,220/5,220 Batha records. | Retain the 20 Salwa s0151 exclusions until a valid provider response exists. |
| Targets, panel and splits | Zero approved targets and zero eligible rows in both holdout folds. The experiment requires the current LOCO manifest produced by `split`. | Approved mapper and coverage configuration, eligible consecutive quarters and sufficient split support. |
| Experiment and reproducibility | Fixture run saved 120 predictions. Reload reproduced 72 fitted-model predictions and verified the exported rows. | Frozen real panel, both supported folds and real-data reload. |
| Manuscript | `docs/manuscript.tex` documents the current methods, map and pending results. | PDF toolchain and completed research results. |

The full Salwa command is `.venv/bin/mheel --config configs/paper_2027.json satellite-archive-batch ahsa_salwa 2021Q3 --stage-mib 400 --segments 1`. Check for a live writer before invoking it. Scene checksums and failures are tracked in the bounded archive review and the paper audit.

Verified 2026-12-13 from repository artifacts and executed pipeline commands. This file distinguishes completed data products from implemented code. No provisional result is approved.

| Component | Expected | Completed | Validated | Remaining |
|---|---:|---:|---:|---:|
| Active road segments | 414 | 414 | 414 | 0 |
| Historical segment-quarters | 8,280 | 8,280 inventory rows | 8,280 keys | 0 inventory rows |
| Quarterly composites | 8,280 | 2 complete | 2 complete | 8,278 complete composites |
| Weather records | 8,280 | 8,260 | 8,260 | 20 |
| Approved sand-cover records | up to 8,280 | 0 | 0 | validation-dependent |
| Eligible forecasting pairs | up to 7,866 | 0 | 0 | validation-dependent |

## Executed in this milestone

- Restricted `configs/project.json` to `ahsa_salwa` and `batha_haradh`; excluded-corridor source files and geometry were preserved.
- Re-verified `geometry.gpkg`: 153 Salwa and 261 Batha one-kilometre segments, EPSG:32639, with 200 m buffers.
- Rebuilt the two-corridor paper audit: 8,280 logical segment-quarter rows and zero currently eligible forecast rows.
- Ran the full automated test suite: 30 tests passed.
- Resumed bounded Sentinel-2 processing without restarting validated work. Salwa s0001 2021Q3 advanced from 1/33 to 2/33 validated scenes (3,974/3,974 buffer pixels observed). Batha s0001 2021Q4 advanced from 1/31 to 2/31 validated scenes (3,999/3,999 buffer pixels observed).
- Reconciled the two complete composites as Salwa s0001 2021Q1 (29/29 scenes) and 2021Q2 (35/35 scenes). Both have 3,974/3,974 observed buffer pixels, source manifests containing every validated catalogue scene ID, and composite hashes matching the GeoTIFFs.
- Started one full, bounded Salwa s0001 2021Q3 writer with `configs/paper_2027.json`, a 400 MiB staging cap, and no diagnostic scene limit. It reuses the existing checksummed Q3 crops. The writer must finish before the Q1/Q2/Q3 diagnostic integration check can run.
- Prepared and technically reviewed a prediction-blind Salwa s0030 independent-assessment candidate packet under `outputs/review/salwa_s0030_independent_candidate/`. The saved provider polygon dated 2024-08-28 covers all ten preselected points; its WV02 reference resolution is 0.5 m, reported source accuracy is 8.47 m, and the exact project-catalogued Sentinel-2 scene is dated 2024-08-29. Stable-feature registration and technical labels are complete; independent human approval remains pending.
- Measured provisional target stability under `outputs/review/target_validation_provisional/`. Across the currently available Salwa s0001 crops, candidate 70%, 80%, 90%, and 95% coverage thresholds all retain the same three 100%-coverage composites (two complete, one partial), so these data cannot discriminate among thresholds. The unapproved default rule maps 97.63%, 97.81%, and 98.06% sand in Q1/Q2/partial-Q3; those values are diagnostics, not research targets.
- Corrected split execution so the primary frozen manifest pools both corridors and assigns roles strictly by target year: 2021–2023 training, 2024 validation, and 2025 testing. Corridor holdouts remain separate supplementary manifests. Automated coverage now includes 31 passing tests.

## Salwa s0030 technical blind review

- Acquired and validated the exact Sentinel-2 product `S2B_MSIL2A_20240829T071619_N0511_R006_T39RUH_20240829T105244` into a lossless 10 m crop (4,000 valid buffer pixels). The saved crop checksum is recorded in the alignment summary.
- Verified that the single dated WV02 footprint (2024-08-28, 0.5 m source resolution, 8.47 m reported source accuracy) covers all ten fixed cells.
- Matched seven permanent divided-road locations before reviewing the cells. On the common 10 m grid the image-to-image road-centre residual is 5.35 m RMSE and 10 m maximum; the junction overlay is saved in `outputs/review/salwa_s0030_independent_candidate/alignment_overlay.png`.
- Technical cell review produced 0 confirmed sand, 1 confirmed non-sand gravel/outcrop cell, and 9 uncertain cells. Six cells are sensitive to the measured alignment error. The frozen classifier was not scored because both confirmed classes are not present.
- This is a technical imagery review pending independent human approval. It does not satisfy the two-class assessment gate and does not approve the mapping model.

## Salwa s0001 2021Q3 live batch

- The full single-writer batch remains active with the 400 MiB staging cap. The live ledger is `outputs/satellite/bounded_archive_review/ahsa_salwa-s0001/2021Q3/live_scene_ledger.csv`.
- The first full pass ended with 33 scenes attempted: 14 checksummed validated crops and 19 failures. Six were interrupted transfers (five B04 and one B11). Thirteen later scenes failed because retained staged bands from earlier products were incorrectly charged against each new product's 400 MiB cap.
- The staging accounting defect is fixed and regression-tested: the cap now applies to the active product, while the existing global 8 GiB free-space guard remains enforced. A checkpoint-safe full rerun is active, reusing all 14 validated crops and completed retained bands. Exact scene IDs and stages remain preserved in the live ledger and refreshed paper audit. The published quarterly composite remains partial and no Q3 target is accepted until the rerun finishes and reconciles all 33 scenes.

## Verified blockers and scientific gates

- The two reported satellite cases did not have zero accepted scenes. Their scenes pass band, CRS, reflectance, SCL, hash, and pixel-coverage checks. Quarter acceptance is blocked because the current implementation requires every catalogued scene to be processed before declaring a composite complete.
- ERA5-Land is complete for Batha. Salwa s0151 is missing all 20 quarters because the provider response for 24.8 N, 50.8 E contained 219,120 non-finite required values; no interpolation was performed.
- Existing reference evidence is development-only and not independently approved. It contains 18 confirmed samples across two in-scope blocks (12 sand, 6 non-sand) plus 42 uncertain samples. The existing threshold rule failed all six confirmed non-sand cases. It cannot be frozen or approved from this evidence.
- No approved minimum-coverage rule, canonical quarterly sand-cover dataset, temporal-change validation, real forecasting panel, frozen chronological splits, research forecasting metrics, or research predictions exist yet.

## Next executable actions

1. Continue the resumable bounded Salwa Q3 and Batha Q4 batches, then define and validate an observation-sufficiency stopping rule so `complete` does not incorrectly mean catalog exhaustion.
2. Obtain independent human review of the completed Salwa s0030 packet and add a new, preselected assessment block with clearly confirmed sand cells. Expand the blinded assessment across both corridors, seasons/years, and difficult non-sand surfaces while keeping it separate from development data.
3. Retry or diagnose the ERA5 24.8 N, 50.8 E cell response without imputation.
4. Only after reference evaluation and coverage sensitivity: freeze the mapping model, generate targets, validate changes, assemble the leakage-safe panel, and run research forecasting experiments.

