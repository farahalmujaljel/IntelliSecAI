# Reference validation and mapper review, 14 December 2026

Branch `work/reference-validation`, created from `origin/main` at `b249c3cbab4fda7cdcfba295da59a10173a17108`. Every label in this document is a technical label from one annotator (Claude). None is human-approved. No quarterly target is approved.

## 1. Reference evidence inventory

**Present on this device**

| Evidence | Path | SHA-256 |
|---|---|---|
| 18 confirmed development points (12 sand, 6 non-sand) | `outputs/imports/drive_2026-12-13/MHEEL_Confirmed_Development_18_Points.csv` | `a12b5ac5…9e3b` (Drive `18LQ9toEiKoI10rKuWlCVQcDTBODxoErH`) |
| Batha s0154 development pilot (30 labels: 5 sand, 4 non-sand, 21 uncertain) | `outputs/imports/drive_2026-12-13/batha_s0154_development_pilot/` | zip `40ec31f3…5f18` (Drive `1phsGm28swR83u6uruV9JWtOMiH-jkq9Y`) |
| Salwa s0001 2021Q1 CDSE crops and composite | `outputs/satellite/bounded_archive_review/ahsa_salwa-s0001/2021Q1/` | zip `840ef13e…6b25` (Drive `1dFI4j_iVUw5DxXdoCY8-Iy0ywcJjN_md`) |
| Salwa 2021Q1–Q4 public-COG composites, 153 segments | `outputs/satellite/cog_archive_review/` | built here by `satellite-cog-archive` |

**Missing on this device.** These are needed from the first device, with that device's checksums.

| Evidence | Exact path on the first device |
|---|---|
| Salwa s0010 review packet | `outputs/review/sand_mapping_cross_corridor_followup/targeted_two_class_screen/ahsa_salwa-s0010/` (`provenance.json`, `two_dimensional_landmarks.csv`, `two_dimensional_fit.json`, `two_dimensional_tie_points.png`, `cell_shift_footprints.png`, `final_blind_review.csv`) |
| Original blind labels, s0020 and s0120 | `outputs/review/sand_mapping_cross_corridor_followup/fresh_assessment/ahsa_salwa-s0020/{blind_review.csv,cell_shift_review.csv}` and `…/ahsa_salwa-s0120/blind_review.csv` |
| Salwa s0030 candidate packet | `outputs/review/salwa_s0030_independent_candidate/` |
| Batha candidate screens | `outputs/review/sand_mapping_cross_corridor_followup/{batha_landmark_screen,sand_front_screen,targeted_two_class_screen}/reference_screen.json` |
| Frozen development logistic model | `outputs/review/sand_mapping_cross_corridor_followup/exploratory_logistic/{exploratory_development_model.joblib,run.json,predictions.csv}` |
| Development import and annotation packets | `outputs/review/sand_mapping_cross_corridor_followup/batha_s0154_development_import/confirmed_development.csv`, `data/raw/annotations/` |
| Earlier target QA | `outputs/review/target_validation_provisional/{coverage_sensitivity.csv,complete_quarter_repeats.json}` |

**Salwa s0010 B03P01 is unchanged.** It stays as one technical non-sand (orchard) label pending project approval, with a 3.03 m fit RMSE, a 5.25 m independent roof-check residual and a stable label at all nine tested positions. The other nine s0010 cells stay uncertain. None of those cells is reused or rescored here. Their packet is on the first device (see [s0010_reference_review.md](s0010_reference_review.md)).

## 2. Provisional mapper diagnosis (development evidence only)

`scripts/reproduce_mapper_findings.py` writes to `outputs/review/reference_validation/mapper_diagnostics/`.

- **Saturation reproduced.** On the Salwa 2021Q1 composites, 116 of 153 buffers are exactly 100% sand and 137 are at or above 95%, as reported.
- **False sand reproduced.** All 6 development non-sand points map as sand, and all 12 sand points map as sand.
- **Scale, offset and band alignment confirmed.** Re-reading the two exact products (`S2A_MSIL2A_20211115T071151_N0500_R106_T39RUH_20230106T013026` and `S2B_MSIL2A_20240925T070619_N0511_R106_T39QVG_20240925T095135`) reproduces the stored NDVI and red–SWIR2 to within 3.4×10⁻⁸ at every point. The stored "red_swir2" (the frozen "ndsi") is (B12 − B04)/(B12 + B04).
- **Cause.** In 610,207 valid Salwa 2021Q1 buffer pixels, the brightness ≥ 0.12 test fails 8 times and the B11 ≥ 0.08 test never fails. Buffer median brightness is 0.32–0.58. The rule therefore reduces to NDVI ≤ 0.2, which almost all desert ground passes. Threshold application and the percentage (100 × sand ÷ valid) are computed as intended; the thresholds themselves are the problem.
- **Masks.** Across Salwa 2021 windows, SCL is 95.8% bare soil (class 5), 0.04% vegetation and 4.1% cloud or cirrus (classes 8–10). No sign that bright sand is systematically masked as cloud.

**Candidates.** `scripts/compare_mapper_candidates.py` scores each candidate by leave-one-block-out (fit on one development block, check on the other):

| Candidate | Salwa→Batha (tp/fp/tn/fn) | Batha→Salwa | Note |
|---|---|---|---|
| Existing rule | 5/4/0/0 | 7/2/0/0 | every non-sand point called sand |
| Frozen red–SWIR2 ≥ 0.11078 | 5/4/0/0 | 7/1/1/0 | needs B12, which the composites lack |
| Logistic (NDVI, red–SWIR2) | 5/0/4/0 | 7/2/0/0 | needs B12 |
| Brightness gap (existing rule, brightness_min at the class-gap midpoint) | 5/0/4/0 | 7/0/2/0 | uses the composites' B04, B08, B11 unchanged |

On the Salwa 2021 composites, the brightness-gap rule (pooled threshold 0.50512) changes 612 segment-quarters as follows:

| | Existing rule | Brightness gap |
|---|---:|---:|
| Segment-quarters at 100% sand | 460 | 0 |
| Median sand (IQR) | 100% | 85.5% (63.6–88.8%) |
| Between-segment SD | 5.4 pp | 26.5 pp |
| Disjoint-half difference, median / p90 | 0.0 / 0.15 pp | 0.40 / 4.55 pp |
| Quarter-to-quarter change, median / p90 | 0.0 / 0.69 pp | 2.08 / 13.6 pp |
| Share of changes above the half-difference p90 | 18% | 31% |

**Frozen before any independent label was opened:** `mapper_diagnostics/frozen_mappers.json` (SHA-256 `773a736d…00c1`). It fixes the inputs (exact L2A BOA reflectance, 10 m grid on multiples of 10 m in EPSG:32639, nearest-neighbour for 20 m bands, SCL 4–7 valid), all four mappers and their parameters, and names `brightness_gap` the primary candidate. The logistic entry was refit from the same 18 rows with `check_sand_development.py`'s parameters. The joblib on the first device remains the authoritative object.

## 3. Independent reference assessment (technical)

**Screen.** `scripts/screen_reference_sites.py` checked 386 previously unused segments. 191 have one dated basemap footprint covering the whole buffer and a catalogued Sentinel-2 scene within 3 days (125 Batha, 66 Salwa). Previews (`site_screen/previews/`, screening only) picked six sites with fixed landmarks constraining both axes. Selection used no mapper output.

**Imagery.** The basemap's dynamic export now refuses scales finer than about 1.1 m, and its zoom-18 tiles are "no data" placeholders at these sites. References are therefore zoom-17 tiles (about 1.09 m) warped to 1 m in EPSG:32639. Each site's dated footprint is the only one covering the box at zoom 17 (`footprint.json`).

| Site | Reference (source, resolution, stated accuracy) | Sentinel-2 product (date, processing) | Shift E/N (m) | NCC | Tile shifts (m) |
|---|---|---|---|---|---|
| Batha s0065 | 2025-04-10 LG04 0.34 m, 5 m | 2025-04-10, exact | −5/−4 | 0.72 | W −6/−4, N −6/−5; E +18/−4, S +22/−1 (dune and road only) |
| Batha s0030 | 2023-03-07 WV02 0.5 m, 5 m | 2023-03-05, original processing 05.09 (flagged) | −5/0 | 0.91 | all within 1 m |
| Batha s0236 | 2024-05-04 WV03 0.31 m, 5 m | 2024-05-03, exact | −2/−3 | 0.87 | within 3 m |
| Salwa s0039 | 2021-11-17 WV02 0.5 m, 5 m | 2021-11-15, exact (nearest scene not public) | −4/0 | 0.88 | within 1 m |
| Salwa s0129 | 2024-10-09 LG01 0.34 m, 5 m | 2024-10-10, exact | −3/+4 | 0.87 | within 1 m |
| Salwa s0143 | 2025-04-06 LG02 0.34 m, 5 m | 2025-04-08, exact | −4/−4 | 0.97 | within 1 m |

**Registration.** Shifts are found by normalised cross-correlation of Sentinel visible brightness with the reference aggregated to 10 m, searched over ±30 m in 1 m steps (`registration.json`, `registration.png`). Tile shifts are independent estimates from the west, east, north and south halves. At s0065 only the tiles containing the compound constrain the along-road axis.

**Labels.** Candidate cells are a fixed 60 m lattice inside each buffer, laid out before labelling (`candidate_cells.csv`). A cell is labelled only when one surface fills its whole shift envelope: the fitted shift ±10 m on each axis, widened to include every tile shift (at s0065, −15 to +22 m along the road). This builds the shift-stability test into every label. Cells read differently on two overlapping sheets were set uncertain (s0129: 43, 75, 95; s0143: 28, 79, 101; s0236: 27). Labels were frozen at 2026-12-14T18:48:37Z with per-site SHA-256 values (`blind_labels_freeze.json`), before any prediction was computed.

| Site | Sand | Non-sand (surface) | Uncertain |
|---|---:|---:|---:|
| Batha s0065 | 16 | 6 (built yard) | 74 |
| Batha s0030 | 3 | 1 (built yard) | 92 |
| Batha s0236 | 0 | 36 (grey-olive gravel plain) | 60 |
| Salwa s0039 | 43 | 0 | 63 |
| Salwa s0129 | 15 | 14 (grey-olive gravel or sparse vegetation) | 77 |
| Salwa s0143 | 42 | 3 gravel + 6 built | 57 |
| **Total** | **119** | **66** | **423** |

Excluded as ambiguous: pale ground with sand hummocks (s0065 south), the beige flat plain that could be a sand sheet or gravel (s0030), white crust patches (s0039), mixed orange-sand and gravel mosaics, road and verge straddles, tracks, and structure edges.

**Scores** (`scripts/score_frozen_mappers.py`, `independent_metrics.json`), as tp/fp/tn/fn with sand as positive:

| Mapper | Both roads | Salwa | Batha | False sand by surface |
|---|---|---|---|---|
| Existing rule | 119/66/0/0 | 100/23/0/0 | 19/43/0/0 | 53 gravel, 13 built |
| **Brightness gap (primary)** | **110/9/57/9** | 91/9/14/9 | 19/0/43/0 | 9 gravel (all at s0129) |
| Frozen red–SWIR2 | 83/43/23/36 | 65/19/4/35 | 18/24/19/1 | 31 gravel, 12 built |
| Logistic | 62/11/55/57 | 43/7/16/57 | 19/4/39/0 | 9 built, 2 gravel |

The brightness-gap rule is perfect at four of six sites. Its errors sit at s0129, where 9 of 14 gravel cells are called sand, and s0143, where 9 of 42 shrub-dotted sand cells are missed.

**What this supports.** A targeted diagnostic only:
- The existing rule cannot separate sand from bright non-sand ground.
- A brightness threshold removes most false sand at the cost of some sand detection.
- The independent units are six sites, and labels within a site are spatially correlated.
- The cells are not a probability sample of buffer area, so no area-weighted or corridor-wide accuracy follows.
- One annotator, without human adjudication.

Because these results show where the brightness-gap rule fails, any revision tuned to s0129 or s0143 must be evaluated on fresh sites. These 185 labels are now spent for selection.

## 4. Target QA on the composites available here

`scripts/cog_target_qa.py` now accepts `--rule-json`, `--name` and `--quarters`. Outputs are in `outputs/review/target_validation_provisional/cog_repeatability_{existing,brightness_gap}/`.

- **Coverage.** Every Salwa 2021 segment-quarter has 100% valid buffer coverage, so the candidate cutoffs (50, 70, 80, 90, 95%) all keep 612 of 612 and cannot be told apart. Common valid pixels equal all buffer pixels.
- **Repeatability.** The figures are in the table in section 2. Under the brightness gap, most quarter-to-quarter changes are within the disjoint-half noise. The Q4 median (80.8%) is below Q1–Q3 (84.6–87.8%), which may be seasonal illumination rather than sand change. That needs checking against 2022–2025 quarters.
- **Pending.** Batha and 2022–2025 need the first device's finalized composites.

## 5. Decisions for project approval

1. **Approve or reject the 185 technical labels.** A human reviewer should check the six sites' footprints, registration overlays and cell sheets (`sites/<segment>/`). s0010 B03P01 stays a separate pending decision.
2. **Mapper.** Reject the existing rule as a target mapper. The existing rule maps all 66 independent non-sand cells as sand. Decide whether the brightness-gap rule is acceptable as the target mapper, given 9 false sand on gravel and 9 missed sand, or whether a revision is needed. A revision needs fresh independent sites.
3. **Coverage rule.** The available complete quarters cannot discriminate the candidate cutoffs. Choose one on principle (for example 80%) or wait for quarters with partial coverage.
4. **Temporal validity.** Under the brightness gap, only 31% of quarter changes exceed the p90 within-quarter noise. Decide whether the target should be quarterly or coarser, and check seasonality before approving targets.

## 6. Transfer to the first device

Copy the files listed in `outputs/review/reference_validation/artifact_manifest.json` (181 files, 36.4 MB: reference images, Sentinel windows, cell sheets, labels, metrics) to the same relative paths and verify each SHA-256:

```bash
.venv/bin/python -c "import hashlib,json;m=json.load(open('outputs/review/reference_validation/artifact_manifest.json'));bad=[f['path'] for f in m['files'] if hashlib.sha256(open(f['path'],'rb').read()).hexdigest()!=f['sha256']];print('ok' if not bad else bad)"
```

To reproduce from scratch (no credentials needed; uses the public COG mirror and basemap):

```bash
.venv/bin/python scripts/reproduce_mapper_findings.py
.venv/bin/python scripts/compare_mapper_candidates.py
.venv/bin/python scripts/screen_reference_sites.py
.venv/bin/python scripts/register_reference_site.py batha_haradh-s0065   # repeat per site
.venv/bin/python scripts/register_reference_site.py ahsa_salwa-s0039 --scene S2A_MSIL2A_20211115T071151_N0500_R106_T39RUH_20230106T013026
.venv/bin/python scripts/blind_cell_sheet.py batha_haradh-s0065          # repeat per site
.venv/bin/python scripts/record_blind_labels.py
.venv/bin/python scripts/score_frozen_mappers.py
```

The basemap is a live mosaic. A rerun fetches whatever the service serves then, so verify that each `footprint.json` still names the same dated source before reusing a label. No credentials, large source imagery or staging files are in Git.
