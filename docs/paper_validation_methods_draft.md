# Draft IEEE text: reference validation, target quality and evaluation design

Status: draft, 15 December 2026, branch `work/reference-validation`. Every number below comes from technical labels by one annotator (Claude) or from unapproved diagnostics. None is a final paper result. Replace bracketed items after human review and the production run.

## A. Reference labels

Reference cells are Sentinel-2 10 m cells on the archive grid (EPSG:32639, snapped to multiples of 10 m). Each site meets three conditions:
- A single dated very-high-resolution footprint covers the whole 200 m buffer. The source is Esri World Imagery: WorldView-2/3 or Legion, 0.34–0.5 m native, served at about 1.1 m.
- A catalogued L2A scene was acquired within three days of the reference date.
- Fixed landmarks constrain alignment both along and across the road.

Candidate cells lie on a fixed 60 m lattice inside the buffer with valid scene classification (SCL 4–7). They were chosen before labelling and without mapper output.

A cell is labelled sand or non-sand only when one surface fills its whole shift envelope: the fitted displacement ±10 m on each axis, widened to include every tile-wise displacement. All other cells are uncertain. Labels were frozen with SHA-256 checksums before any prediction was opened.

The present set has 185 labelled cells (119 sand, 66 non-sand) and 423 uncertain cells. They come from six sites and six reference images: Batha–Haradh s0030, s0065 and s0236, and Al-Ahsa–Salwa s0039, s0129 and s0143. [Human review: two independent reviewers, agreement, adjudication; report counts after `check_human_review.py`.]

## B. Registration

The reference luminance is aggregated to 10 m and aligned to the Sentinel-2 visible mean (B02–B04) by normalised cross-correlation. The search covers ±30 m in 1 m steps over the site, and separately over its west, east, north and south halves.

| Site | Fitted shift (m) | NCC | Tile shifts |
|---|---|---|---|
| s0030 | −5/0 | 0.91 | within 1–3 m of the fit |
| s0236 | −2/−3 | 0.87 | within 1–3 m of the fit |
| s0039 | −4/0 | 0.88 | within 1–3 m of the fit |
| s0129 | −3/+4 | 0.87 | within 1–3 m of the fit |
| s0143 | −4/−4 | 0.97 | within 1–3 m of the fit |
| s0065 | −5/−4 | 0.72 | east and south halves differ by up to 27 m |

At s0065 only the compound constrains the along-road axis, so its envelope spans −15 to +22 m.

## C. Sand-mapper comparison and candidate selection

The configured rule labels a pixel sand when NDVI ≤ 0.2, brightness (B04+B08+B11)/3 ≥ 0.12 and B11 ≥ 0.08. Desert brightness lies between 0.32 and 0.58, so the rule reduces to the NDVI test. On Salwa 2021Q1 it maps 116 of 153 buffers as exactly 100% sand.

Four mappers were compared on 18 development points from two blocks, training on one block and testing on the other. Only a brightness-gap rule separated both classes in both directions: the configured rule with its brightness minimum raised to the pooled development class-gap midpoint, 0.5051. It was frozen and pre-registered before the independent labels were opened (record SHA-256 `773a736d…00c1`).

**Table V1 (provisional).** Frozen mappers on the 185 technical labels.

| Mapper | TP/FP/TN/FN | Accuracy | Balanced acc. | Sand recall | Specificity | IoU (sand) |
|---|---|---|---|---|---|---|
| Configured rule | 119/66/0/0 | 0.643 | 0.500 | 1.000 | 0.000 | 0.643 |
| Brightness gap | 110/9/57/9 | 0.903 | 0.894 | 0.924 | 0.864 | 0.859 |
| Red–SWIR2 threshold | 83/43/23/36 | 0.573 | 0.523 | 0.697 | 0.348 | 0.512 |
| Development logistic | 62/11/55/57 | 0.632 | 0.677 | 0.521 | 0.833 | 0.477 |

For a binary map the sand F1 equals the Dice coefficient. The brightness gap is perfect on Batha–Haradh (19 sand, 43 non-sand). On Al-Ahsa–Salwa it scores 91/9/14/9, with balanced accuracy 0.759 and specificity 0.609.

Cells within a site are dependent. The intra-site correlation of errors is 0.17, a design effect of 6.0, so the 185 cells carry about 31 independent observations. Resampling whole sites gives a 95% interval of 0.80–1.00 for accuracy and 0.49–1.00 for specificity. With six sites these intervals are coarse and serve only as an indication.

All 18 brightness-gap errors fall within the narrow brightness range where the classes overlap at two Salwa sites:
- At s0129, nine grey-olive gravel cells have brightness 0.507–0.524 and are called sand. The five gravel cells classified correctly lie at 0.489–0.503.
- At s0143, nine sand cells with sparse shrubs lie at 0.442–0.503 and are missed.

Brightness alone cannot separate these surfaces. These labels were not used to retune the threshold.

## D. Representativeness

The six sites were chosen for landmarks and dated coverage, not by probability sampling:
- Built and paved surfaces are over-represented.
- Sabkha, bright bare soil, rock and vegetation are absent.
- No reference date falls in July–September.
- 70% of candidate cells were excluded as uncertain, so mixed cells and edges are not represented.

The present metrics therefore describe these cells only. They support a targeted diagnostic, not a corridor-wide accuracy claim.

A two-stage probability design is specified for the representative assessment:
- **Stage 1:** 30 segments per corridor are drawn from the 185 eligible screened segments. Strata are corridor × reference image date.
- **Stage 2:** five cells per frozen-map class are drawn in each segment.

Inclusion probabilities are retained. Accuracy is estimated with Horvitz–Thompson weights, with segments as clusters. Under the six-site correlation, about 250 cells (about 26 segments per corridor at 10 cells each) give a standard error near 0.03 for overall accuracy.

## E. Valid coverage

In Salwa 2021 every one of the 612 segment-quarters is fully observed, so every candidate cutoff from 50% to 99% keeps all of them. This archive cannot choose a cutoff empirically. `coverage_rule_assessment.py` reports what a cutoff would cost on the full archive:
- retained segment-quarters, rejected ones by cause, and forecast rows with complete lag, issue and target quarters, per split, segment and target quarter
- the relation between within-quarter noise and coverage or observation density

[Insert after the full archive.]

## F. Temporal target reliability

Two disjoint half composites per segment-quarter (alternating scenes) estimate the within-quarter noise. Under the brightness gap in Salwa 2021, the half-split difference has median 0.40 pp and 90th percentile 4.55 pp. The absolute quarter-to-quarter change has median 2.08 pp and 90th percentile 13.6 pp.

The share of changes exceeding noise depends on the criterion:

| Criterion | Share of changes exceeding it |
|---|---|
| Pooled 90th percentile of the half-split difference | 31% |
| Same, divided by √2 for full composites | 38% |
| The larger half-split difference of the two quarters, segment by segment | 80% |

Between-segment differences explain 96.7% of the variance of segment-quarter sand percent. The median within-segment standard deviation over quarters is 2.3 pp. A level metric such as R² will therefore look high even for a model that forecasts no change. Evaluation must include skill relative to persistence and the R² of the forecast change.

## G. Seasonal illumination

Mapped sand rises and falls with solar zenith (Fig. V2):
- Mean mapped sand is 68.9%, 74.8%, 73.3% and 66.6% for Q1–Q4 2021.
- Mean scene solar zenith is 42.6°, 19.2°, 23.1° and 43.5°.

On the common valid footprint, every brightness stratum changes in the same direction between consecutive quarters:
- Q1→Q2: +2.7% to +3.5%
- Q2→Q3: −0.6% to −4.3%
- Q3→Q4: −2.0% to −3.9%

A segment-wide uniform brightness scaling reproduces 96% of the mean Q3→Q4 change (−6.40 of −6.66 pp; correlation 0.93 across segments) and 96% of the Q1→Q2 change. The median residual is 0.6–1.1 pp.

A fixed brightness threshold is sensitive: near 0.505, raising the threshold by 0.01 removes on average 4.1 pp of mapped sand. A whole-scene darkening of about 2.7% therefore moves the target by about as much as the observed Q4 drop.

The supported finding is that most of the 2021 quarter-to-quarter signal under the brightness gap is a near-uniform seasonal brightness shift. The cause is a hypothesis: Sun–view geometry not corrected by L2A, or a real seasonal surface change such as moisture or dust. Separating them needs stable invariant surfaces and a second year. No seasonal threshold adjustment is made without separate development evidence and fresh evaluation.

## H. Forecast evaluation design

The evaluation uses the configured protocol:
- Leave one corridor out.
- Train on target years 2021–2023 of the development corridor.
- Validate on 2024 of the development corridor.
- Test on 2025 of the held-out corridor.

The models are:
- persistence
- seasonal naïve, on its matched subset
- linear regression
- XGBoost with and without weather (the weather ablation)
- random forest with weather

Preprocessing is fitted on training rows only. Hyperparameters are chosen by validation MAE.

Metrics:
- MAE, RMSE and R², pooled and per corridor, on each model's rows and on the subset every model predicted
- for change skill: MAE skill against persistence, R² of the forecast change, R² after removing each segment's mean, and the share of large observed changes whose sign is forecast, pooled and by target season

All metrics are recomputed from the saved predictions, and the saved models are reloaded to reproduce them.

## I. Limitations to state

- One technical annotator; human review pending.
- Six targeted sites.
- Reference imagery at about 1.1 m display resolution.
- 2022–2023 composites use the original ESA processing in place of the 2024 reprocessing.
- The brightness threshold is sensitive to seasonal brightness shifts.
- The target measures exposed sand in the corridor buffer, not sand on the carriageway or crash risk.
