# MHEEL IntelliSecAI 2027 — Repository Audit and Scientific Validation

**Audit snapshot:** 2026-12-15T01:04:29+03:00  
**Branch/commit:** `main` / `b249c3cbab4fda7cdcfba295da59a10173a17108`  
**Latest commit date:** 2026-12-14T17:12:30+03:00  
**Verdict: NOT READY — insufficient data or scientific validation.**

> Scope is strictly Al-Ahsa–Salwa and Al-Batha–Haradh, 2021Q1–2025Q4. The response variable is sand-cover percentage inside 200 m road-segment buffers; it is not verified sand accumulation on pavement.

## Executive finding

Geometry is reproducible and all 414 scoped segments are valid. ERA5-Land supplies 8,260/8,280 expected segment-quarters; Salwa s0151 remains absent for all 20 quarters. Sentinel catalogues are complete, but raster compositing is still active and incomplete. Crucially, the sand rule and minimum valid-coverage threshold are unfrozen, no independent two-class validation set has scientific approval, no quarterly target is approved, and no real forecasting panel or held-out prediction exists. Consequently, model performance is **not evaluated**, not zero.

## 1. Repository and execution state

The local `HEAD` equals remote `origin/HEAD` (`b249c3cbab4fda7cdcfba295da59a10173a17108`). The working tree was not clean: `M scripts/cog_target_qa.py`, ` M src/mheel/cog_archive.py`, `?? docs/paper_readiness_audit_latest.md`, `?? scripts/generate_paper_readiness_audit.py`. These pre-existing edits were preserved.

Active processing jobs at snapshot: 1. A `satellite-cog-archive all --workers 10 --accept-other-processing` process was running; its outputs were not interrupted.

Evidence: `configs/paper_2027.json`, `src/mheel/cog_archive.py`, `outputs/satellite/cog_archive_review/`, `data/interim/cog_archive/`, and Git metadata.

Implemented ≠ executed ≠ validated: panel construction, leakage-safe splits, persistence/seasonal-naïve baselines, linear regression, and XGBoost are implemented, but their research gates reject the current unfrozen target configuration. Synthetic outputs are test fixtures and are excluded from paper results.

## 2. Updated Data Coverage

| Indicator | Al-Ahsa–Salwa | Al-Batha–Haradh | Total |
|---|---:|---:|---:|
| Road length (km) | 152.7227 | 260.6728 | 413.3955 |
| Road segments | 153 | 261 | 414 |
| Expected segment-quarters | 3,060 | 5,220 | 8,280 |
| Unique catalogued acquisitions | 1,570 | 1,645 | 3,215 |
| Completed composites | 890 | 1 | 891 |
| Validated weather records | 3,040 | 5,220 | 8,260 |
| Development labels | 9 | 9 | 18 |
| Independently approved validation labels | 0 | 0 | 0 |
| Approved quarterly targets | 0 | 0 | 0 |
| Eligible forecast pairs | 0 | 0 | 0 |
| Evaluated segments | 0 | 0 | 0 |

Catalogue acquisition totals are unique within each corridor but may refer to the same physical acquisition across corridor footprints; they are therefore not a global de-duplicated scene total. Composite counts are de-duplicated by segment-quarter across CDSE and COG backends, retaining the most complete record.

## 3. Geometry and spatial processing

The original files are `data/raw/roads/Al_Ahsa_Salwa_Route3_2km_Study_Area.kmz` (Drive file `1xNfbLtuJdQbYM0Wap_bYy_mrfBC0yKPz`) and `data/raw/roads/Haradh_Al_Batha_GeoJSON_2km_Study_Area.kmz` (Drive file `1y4QnItx-MbKElMl2m7MPv30okMKyEmWj`). SHA-256 values and the source folder are preserved in `data/processed/road_source_provenance.json`.

KML coordinates are read as EPSG:4326, reprojected to EPSG:32639, and split with Shapely `substring` at cumulative 1,000 m chainages. Terminal segments are retained (Salwa 722.7329 m; Batha 672.8030 m). Per-segment buffers use 200 m and flat caps. All segment and buffer geometries are valid. Adjacent/curved buffers overlap by 201,225.40 m² (Salwa) and 215,983.01 m² (Batha); analyses are per segment, so overlap is intentional and must not be summed as unique corridor area.

Each raster grid is snapped outward to 10 m multiples in EPSG:32639. B04 and B08 are native 10 m; B11 and SCL are native 20 m and are aligned to the 10 m segment grid with nearest-neighbour resampling. The same rasterized buffer mask is used for all scenes in a segment. Evidence: `src/mheel/geometry.py`, `src/mheel/cog_archive.py`, and `data/processed/geometry.gpkg`.

## 4. Satellite processing

Both workflows use Sentinel-2 Level-2A. The original route inventories CDSE STAC/OData products and bounded native assets; the current public workflow matches each CDSE scene to Earth Search COGs by platform, date, MGRS tile and acquisition time. It reads B04, B08, B11 and SCL, masks to SCL classes 4/5/6/7 plus nonzero DN, applies baseline-aware BOA offset/10,000 scaling, and forms per-pixel quarterly medians. Duplicate catalogue IDs are removed during inventory and public items are keyed by collection/id. Different processing runs are accepted only under the explicit `--accept-other-processing` option and recorded as substitutions.

A `complete` composite means all catalogued scene windows for that segment-quarter were read; it does **not** mean the mapping or target is approved. Current counts below are a live-job snapshot.

| Quarter | Salwa cat. | Salwa complete/partial/missing | Batha cat. | Batha complete/partial/missing | Weather Salwa/Batha | Approved targets |
|---|---:|---:|---:|---:|---:|---:|
| 2021Q1 | 76 | 153/0/0 | 85 | 0/0/261 | 152/261 | 0 |
| 2021Q2 | 86 | 153/0/0 | 83 | 0/0/261 | 152/261 | 0 |
| 2021Q3 | 84 | 153/0/0 | 85 | 0/0/261 | 152/261 | 0 |
| 2021Q4 | 77 | 153/0/0 | 84 | 1/0/260 | 152/261 | 0 |
| 2022Q1 | 74 | 125/28/0 | 78 | 0/0/261 | 152/261 | 0 |
| 2022Q2 | 72 | 153/0/0 | 82 | 0/0/261 | 152/261 | 0 |
| 2022Q3 | 71 | 0/0/153 | 80 | 0/0/261 | 152/261 | 0 |
| 2022Q4 | 74 | 0/0/153 | 80 | 0/0/261 | 152/261 | 0 |
| 2023Q1 | 52 | 0/0/153 | 55 | 0/0/261 | 152/261 | 0 |
| 2023Q2 | 66 | 0/0/153 | 65 | 0/0/261 | 152/261 | 0 |
| 2023Q3 | 82 | 0/0/153 | 86 | 0/0/261 | 152/261 | 0 |
| 2023Q4 | 66 | 0/0/153 | 69 | 0/0/261 | 152/261 | 0 |
| 2024Q1 | 59 | 0/0/153 | 57 | 0/0/261 | 152/261 | 0 |
| 2024Q2 | 77 | 0/0/153 | 80 | 0/0/261 | 152/261 | 0 |
| 2024Q3 | 85 | 0/0/153 | 86 | 0/0/261 | 152/261 | 0 |
| 2024Q4 | 109 | 0/0/153 | 110 | 0/0/261 | 152/261 | 0 |
| 2025Q1 | 57 | 0/0/153 | 62 | 0/0/261 | 152/261 | 0 |
| 2025Q2 | 100 | 0/0/153 | 109 | 0/0/261 | 152/261 | 0 |
| 2025Q3 | 104 | 0/0/153 | 109 | 0/0/261 | 152/261 | 0 |
| 2025Q4 | 99 | 0/0/153 | 100 | 0/0/261 | 152/261 | 0 |

Valid-pixel coverage is recorded per completed composite in each `coverage.csv`; no threshold is scientifically approved, so the audit does not aggregate it into an approval statistic. Scene validation/rejection ledgers are in each `scene_audit.json`, and run summaries are in `outputs/satellite/cog_archive_review/_runs/`. Processing limitations are therefore only partly resolved: the COG route removes full-product download pressure, but archive completion and scientific target validation remain unresolved.

## 5. Meteorological verification

ERA5-Land time-series retrieval contains hourly 10 m u/v wind, 2 m temperature, 2 m dew point and total precipitation. Derived quarterly fields include mean/max wind speed, mean temperature/dew point, rainfall sum, relative humidity, u/v means and directional means. Temperatures remain kelvin, wind is m s⁻¹, and precipitation is summed from hourly metres. The returned 0.1° cells are matched to each segment midpoint using the CDS nearest grid convention; identical grid cells are retrieved once and shared reproducibly. Each quarter ends at 23:00 UTC and records a 23:59:59 UTC feature cutoff. Product publication latency remains unverified, so retrospective availability is an assumption requiring manuscript disclosure.

There are 3,040 Salwa records (152 segments × 20) and 5,220 Batha records (261 × 20). `ahsa_salwa-s0151` has zero records: the source cell returned non-finite values and the pipeline correctly rejected rather than zero-filled them. Evidence: `data/processed/weather_archive.csv`, `outputs/weather/archive_report.json`, `outputs/weather/missing_segment_quarters.csv`, `outputs/weather/segment_grid_lookup.csv`, and `src/mheel/weather_archive.py`.

## 6. Reference data and independent mapping validation

The verified development set remains 18 labels: Salwa s0050 has 7 sand/2 non-sand and Batha s0154 has 5 sand/4 non-sand. These labels were used for development and cannot support independent accuracy. Candidate dated Esri/Maxar packets and registered blind-review cells exist under `outputs/review/`, including Salwa s0030 and Batha s0254, but they remain pending independent human approval and do not supply an approved two-class evaluation set. The repository currently identifies no unused active-corridor site with independently approved examples of both classes.

Accordingly, confusion matrix, IoU, Dice, precision, recall, F1, accuracy, specificity, corridor-specific accuracy and independent sample size are **not available**. Resolution requires a frozen, classifier-blind, spatially independent, quarter-matched reference set with both classes in both corridors, documented registration error, at least two independent sites, and supervisor-approved labels.

## 7. Targets, temporal change, and forecast readiness

No scientifically approved quarterly target exists. The provisional rule (`NDVI ≤ 0.20`, brightness ≥ 0.12, B11 ≥ 0.08; SCL 4/5/6/7) has diagnostic outputs only. The coverage threshold is null/unapproved. Provisional Salwa changes of 0.176 and 0.201 percentage points are explicitly marked uninterpretable; they are smaller than or comparable to within-quarter variability and do not establish real surface change.

For every target quarter from 2021Q2 through 2025Q4, the expected count is 414 pairs, but approved current targets = 0, approved next targets = 0, eligible pairs = 0, and excluded pairs = 414. The common exclusion is missing approved consecutive targets; 20 rows additionally lack Salwa s0151 weather where that issue quarter is required. The theoretical 7,866 transitions are capacity only, not supervised rows.

| Issue → target | Expected | Available target composites | Approved current/next | Weather | Eligible | Excluded |
|---|---:|---:|---:|---:|---:|---:|
| 2021Q1 → 2021Q2 | 414 | 153 | 0/0 | 413 | 0 | 414 |
| 2021Q2 → 2021Q3 | 414 | 153 | 0/0 | 413 | 0 | 414 |
| 2021Q3 → 2021Q4 | 414 | 154 | 0/0 | 413 | 0 | 414 |
| 2021Q4 → 2022Q1 | 414 | 125 | 0/0 | 413 | 0 | 414 |
| 2022Q1 → 2022Q2 | 414 | 153 | 0/0 | 413 | 0 | 414 |
| 2022Q2 → 2022Q3 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2022Q3 → 2022Q4 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2022Q4 → 2023Q1 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2023Q1 → 2023Q2 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2023Q2 → 2023Q3 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2023Q3 → 2023Q4 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2023Q4 → 2024Q1 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2024Q1 → 2024Q2 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2024Q2 → 2024Q3 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2024Q3 → 2024Q4 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2024Q4 → 2025Q1 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2025Q1 → 2025Q2 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2025Q2 → 2025Q3 | 414 | 0 | 0/0 | 413 | 0 | 414 |
| 2025Q3 → 2025Q4 | 414 | 0 | 0/0 | 413 | 0 | 414 |

Exact quarter matching and feature cutoffs are implemented in `src/mheel/panel.py`; chronological and leave-one-corridor-out manifests are implemented in `src/mheel/splits.py`. Neither can be scientifically frozen because `data/processed/targets.csv` and `data/processed/panel.csv` do not exist. There are no duplicate real panel rows because there is no real panel.

## 8. Forecasting model performance

Persistence, seasonal-naïve, linear regression and XGBoost variants are implemented in `src/mheel/models.py`, `src/mheel/experiments.py`, and `src/mheel/cli.py`. No scientifically valid experiment has run on scoped real targets. Training/validation/test counts and MAE/RMSE/R² are therefore **not evaluated**. Files under `outputs/synthetic/` are software tests, and exploratory outputs outside the scoped corridors or based on provisional targets are not manuscript evidence.

## 9. Scientific Readiness Assessment

| Component | Current status | Evidence | Remaining blocker |
|---|---|---|---|
| Geometry | Validated | `geometry.gpkg`; `geometry.py` | None for scoped geometry |
| Satellite processing | Partial, active | archive inventories; COG coverage/run ledgers | Finish 8,280 composites and audit substitutions/failures |
| Weather processing | 8,260/8,280 | weather archive and reports | Salwa s0151; availability latency |
| Reference-data provenance | Partial | dated reference packets/provenance JSON | Independent provider/licence and approval chain |
| Independent labels | Blocked | pending blind-review packets | Approved two-class labels in both corridors |
| Sand-mapping validation | Blocked | provisional diagnostics only | Frozen algorithm plus untouched evaluation set |
| Quarterly targets | 0 approved | config target version is unfrozen | Mapping and coverage approval |
| Temporal change validation | Blocked | provisional stability diagnostics | Registration/masking/seasonality uncertainty |
| Forecast dataset | 0 eligible | no targets.csv or panel.csv | Approved consecutive targets |
| Dataset splits | Not executed | split code only | Eligible real panel |
| Baseline evaluation | Not evaluated | baseline code only | Held-out real observations |
| ML model evaluation | Not evaluated | experiment code only | Same matched held-out observations |

## 10. Claim-to-Evidence Register

| Manuscript claim | Verified value | Repository path | Verification method | Status |
|---|---:|---|---|---|
| Scoped corridor length | 413.3955 km | `data/processed/geometry.gpkg` | EPSG:32639 line length sum | Verified |
| Scoped segments | 414 | `geometry.gpkg` | Layer row count | Verified |
| Spatial unit | 1,000 m, terminal remainder retained | `src/mheel/geometry.py` | Code inspection and length distribution | Verified |
| Analysis buffer | 200 m each side, flat caps | `src/mheel/geometry.py` | Code inspection | Verified |
| Expected segment-quarters | 8,280 | config + geometry | 414 × 20 | Verified theoretical |
| Potential forecast transitions | 7,866 | config + geometry | 414 × 19 | Verified theoretical only |
| Completed composites at snapshot | 891 | `outputs/satellite/*archive_review/` | De-duplicated segment-quarter coverage ledgers | Executed, not target-approved |
| Weather segment-quarters | 8,260 | `data/processed/weather_archive.csv` | Unique segment/issue-quarter count | Validated |
| Salwa s0151 weather | 0/20 | weather archive + missing report | Exact ID count | Unresolved |
| Development labels | 12 sand, 6 non-sand | review packets/status artifacts | Label ledger count | Development only |
| Independent validation labels | 0 approved | blind review/status artifacts | Approval-state audit | Blocked |
| Approved quarterly targets | 0 | config and absence of targets.csv | Gate/status audit | Blocked |
| Eligible forecast rows | 0 | absence of panel.csv | Required-target gate audit | Blocked |
| Held-out model results | none | absence of research predictions | Artifact and gate audit | Not evaluated |

## 11. IEEE manuscript-ready text

### III. Study Area and Data

#### A. Study Area and Spatial Units

The study considered two highway corridors in eastern Saudi Arabia: Al-Ahsa–Salwa (152.7227 km) and Al-Batha–Haradh (260.6728 km). Source KML geometries in WGS 84 were projected to UTM zone 39N (EPSG:32639) and divided by chainage into nominal 1-km units, retaining the terminal remainders. This produced 153 and 261 segments, respectively (414 total; 413.3955 km). Each segment was buffered by 200 m on both sides using flat end caps. The response domain is therefore surrounding land within the segment buffer and must not be interpreted as verified material accumulated on the pavement.

#### B. Satellite Imagery

Sentinel-2 Level-2A imagery was catalogued for 2021–2025. Red (B04, 10 m), near-infrared (B08, 10 m), short-wave infrared (B11, 20 m), and scene-classification (SCL, 20 m) bands were aligned to a segment-specific 10-m UTM grid. B11 and SCL were resampled by nearest neighbour. Pixels in SCL classes 4, 5, 6, and 7 with nonzero band values were retained, baseline-specific BOA scaling was applied, and quarterly reflectance composites were calculated by the per-pixel median. Archive processing was incomplete at the audit cutoff; a completed raster composite was not treated as an approved response target.

#### C. Meteorological Data

Hourly ERA5-Land time series provided 10-m wind components, 2-m air temperature, 2-m dew-point temperature, and total precipitation. Records were matched from the nearest 0.1° returned grid cell to segment midpoints and aggregated by calendar quarter. Wind-speed summaries were derived from the vector components, temperature remained in kelvin, and hourly precipitation depth in metres was summed. The archive contained 8,260 of 8,280 expected segment-quarter records; all 20 records for Al-Ahsa–Salwa segment s0151 were unavailable because its returned cell contained non-finite values.

#### D. Dataset Coverage

The theoretical spatiotemporal design comprised 8,280 segment-quarters and 7,866 adjacent-quarter transitions. These values describe capacity, not the available supervised sample. At the audit cutoff, no sand-cover mapping rule, valid-pixel threshold, or quarterly target had scientific approval; consequently, the eligible forecasting sample contained zero observations.

### IV. Verified Methodological Details

Quarter-ahead examples are designed to pair features available through the end of quarter t with sand-cover response in quarter t+1. The implementation enforces exact segment identifiers and consecutive calendar quarters, records feature cutoffs, and provides chronological and corridor-holdout split builders. These safeguards have not yet been exercised on an approved real panel. Satellite mapping must be frozen before target generation, and its accuracy must be assessed on classifier-blind, spatially independent, quarter-matched labels that were not used for rule development or selection.

### VI. Available Results

Only data-engineering results are currently defensible. The two corridors comprise 414 valid spatial units, and ERA5-Land coverage is 99.76% (8,260/8,280). Satellite catalogue coverage is complete, whereas compositing remained active and incomplete at the audit cutoff. No independent sand-mapping accuracy, approved quarterly sand-cover target, eligible forecast observation, or held-out model metric was available. Forecast MAE, RMSE, and R² must therefore be reported as not evaluated.

### Limitations requiring disclosure

The response represents buffer-scale surface sand cover rather than observed pavement accumulation. Reference labels are insufficient for independent two-class accuracy assessment; the current sand rule and coverage threshold are provisional; temporal differences have not been separated from registration error, masking variation, seasonal spectral effects, or classification noise; Salwa s0151 lacks weather data; and ERA5-Land publication latency at the forecast issue time has not been verified.

## 12. Final Blocker Report

| Blocker | Root cause / consequence | Files | Corrective action | Human? | Acceptance criterion |
|---|---|---|---|---|---|
| Satellite archive incomplete | Active multi-year processing; no full target lattice | `cog_archive.py`; COG run/coverage ledgers | Finish jobs; reconcile failures and processing substitutions | Codex can execute; review needed | 8,280 unique coverage ledgers, zero unexplained failures |
| Salwa s0151 weather missing | Non-finite CDS cell; 20 feature rows absent | weather archive/report/lookup | Verify neighbour-cell substitution scientifically or document exclusion | Supervisor approval | 20 validated rows with approved rule, or predeclared exclusion |
| Reference provenance incomplete | Candidate imagery/labels lack independent approval | `outputs/review/**` | Freeze source, licence, dates, CRS, resolution, registration and annotator trail | Yes | Signed provenance and immutable checksums |
| No independent two-class set | Development labels and technical reviews are not ground truth | blind-review packets | Independent expert labels at unused sites in both corridors | Yes | Both classes, ≥2 sites/corridor, classifier-blind and untouched |
| Sand mapper unvalidated | No eligible reference set | target diagnostics/config | Freeze version; evaluate once on untouched set | Yes for approval | Report full confusion/IoU/Dice/precision/recall/F1/OA/specificity by corridor |
| Coverage threshold unapproved | Sensitivity diagnostics insufficient | target status/config | Predefine threshold from defensible QC study | Yes | Signed threshold before target generation |
| No approved targets | Upstream gates unresolved | absent `targets.csv` | Generate auditable pixel counts after approvals | Yes | Every row has source, counts, coverage, QC and approval |
| Temporal changes unverified | Only provisional small changes | stability/change diagnostics | Multi-date registration and repeatability analysis | Yes | Change exceeds predefined uncertainty and passes QC |
| No real panel/splits | Zero approved targets | absent panel/split manifests | Build, validate, freeze chronological and spatial splits | Codex after approvals | No duplicates/leakage; all predictors available at cutoff |
| No forecasting evaluation | No eligible held-out observations | experiment code only | Run matched baselines and ML models on same holdout | Codex after approvals | Saved predictions, manifests, hyperparameters and reproducible metrics |

## Final verdict

**NOT READY — insufficient data or scientific validation.** Geometry is ready and weather is nearly complete, but independent mapping validation, approved targets, an eligible real forecast panel, leakage-safe frozen splits, and held-out model evaluation are all absent. The active satellite job improves engineering coverage but cannot by itself change this scientific verdict.

Machine-readable companion: `outputs/audit/paper_readiness_latest.json`.
