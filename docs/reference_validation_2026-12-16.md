# Reference validation, 16 December 2026: illumination and review readiness

This continues `docs/reference_validation_2026-12-15.md`, which is unchanged. Nothing here changes the frozen brightness-gap candidate (brightness ≥ 0.505116656422615) or the original rule. No threshold was tuned on the six evaluation sites, no human label was created and nothing was approved.

## 1. Handover

- **Branch:** `work/reference-validation` was pushed on 15 December with commits `4fdc8c3..9e9d583`, without a force push.
- **Credentials:** the branch's changes against `origin/main` contain no credentials. The only matches are the transfer tool's own refusal patterns and its tests.
- **Imagery and binaries:** no image, raster, archive or model file is tracked.
- **Packages for Farah.** All are in `outputs/transfer/` with `.sha256` files beside them, and all were rechecked on 16 December.

  | Package | Files | Size (unpacked / compressed) | SHA-256 |
  |---|---|---|---|
  | `reference_validation_181_2026-12-15.tar.gz`, unchanged | 116 | 1.92 MB / 1.17 MB | `6b111fe0…8501b` |
  | `reference_validation_transfer_2026-12-16.tar.gz`, built from `2047cdc`; supersedes the 15 December full package | 149 | 5.53 MB / 1.89 MB | `8671d7d396678483365bb49a8f54cbd0ffe6fc04ac8fd67c100c16d08d456ccd` |
  | `human_review_reviewer_bundle_2026-12-16.zip`, for reviewers only | 7 | 196 KB | `c621a270…886aa4` |

  - **Esri exports:** 686 are excluded from the full package.
  - **What the full package's PNGs are:** Copernicus Sentinel-2 cell maps and the two paper figures. None is Esri imagery.
  - **Sealed key:** the full package holds `sealed/key.csv` for the coordinator, and it must not reach reviewers.
- **Primary-device package:** `primary_device_transfer.tar.gz` had still not reached this Mac on 16 December. It isn't here, in Google Drive or on GitHub. Once it arrives:
  - `scripts/artifact_transfer.py verify` checks the files packed in it.
  - `scripts/artifact_transfer.py reconcile <package manifest> <inventory.csv>` compares what was packed (83) with the full 126-file inventory. The 43 image or raster files Farah held back show as `inventory_only`, and any checksum mismatch fails the command.

## 2. Human review: ready to start once access is confirmed

**Imagery is unchanged.** `scripts/check_reference_currency.py` re-fetched the live World Imagery tiles at all six sites. They are byte-for-byte identical to the tiles registered on 14 December, and the live capture dates equal the recorded ones:

| Site | Capture date |
|---|---|
| Salwa s0039 | 2021-11-17 |
| Salwa s0129 | 2024-10-09 |
| Salwa s0143 | 2025-04-06 |
| Batha s0030 | 2023-03-07 |
| Batha s0065 | 2025-04-10 |
| Batha s0236 | 2024-05-04 |

Reviewers can therefore view the exact dated image online in an Esri viewer, instead of receiving exported chips. The report is `human_review/reference_currency.json`. Rerun it on the day labelling starts and again when it ends.

**Reviewer bundle:** `outputs/transfer/human_review_reviewer_bundle_2026-12-16.zip`, 196,317 bytes, SHA-256 `c621a27038a29cece3fa2454d50b04c1ec4775d508ed89a8a670f301bf886aa4`. It holds:
- `README.md`, the protocol
- `review_sheet.csv`, blank
- `cells.csv`, with registered centres added
- `cells.geojson`
- `cells_registered.geojson`: 608 registered 10 m cells and 608 shift envelopes, for overlay on the imagery
- `review.html`, which now works without chips and shows each cell's registered centre
- `reference_currency.json`

`scripts/build_reviewer_bundle.py` refuses to pack the sealed key, chips, technical labels or predictions. The packed files were checked and contain none of them.

**Instructions.** The step-by-step reviewer procedure is in `docs/human_review_protocol.md` under "Imagery and lawful access", and is copied into the bundle's README. Each reviewer:
- views World Imagery online in ArcGIS Map Viewer with the envelope layer loaded
- checks the capture date
- judges only the cyan envelope, using sand, non-sand, uncertain or unusable
- does not save or screenshot the imagery
- exports the sheet to the coordinator

The adjudicator follows the same procedure.

**Still needed before labelling starts:**
- written methods-lead confirmation that each reviewer may view World Imagery under the applicable Esri terms
- names for the two reviewers and the adjudicator
- a short pilot to record the time per cell

Salwa s0010 B03P01 stays outside this package until its packet arrives and is reviewed on its own.

## 3. Illumination-robust sand mapping

**What the archived features allow.** The archive keeps three bands: red (B04), NIR (B08) and SWIR1 (B11). On the 18 development points (Salwa s0050, Batha s0154; 12 sand, 6 non-sand):
- **Brightness** separates the classes: sand 0.534–0.589, non-sand 0.404–0.477.
- **No ratio of those three bands separates them**, including NDVI, SWIR1/NIR and SWIR1/red. With the archived bands alone, the classes differ in magnitude, not spectral shape, so no illumination-invariant rule can be built from them.
- **The blue and green bands** separate them by a wide margin:
  - (red − blue)/(red + blue): sand 0.323–0.395, non-sand 0.181–0.243
  - green–blue
  - SWIR1–blue
- **Physical basis:** iron-oxide coatings redden aeolian sand.

Testing a red-blue rule over time therefore needed B02.

**Targeted blue read.** `scripts/development_blue_windows.py` read only B02:
- **Segments:** a fixed systematic subset of 30 Salwa segments (every fifth from s0003). It excludes the six evaluation sites and every segment with a reference packet or development points: s0010, s0020, s0030, s0039, s0050, s0120, s0129, s0143.
- **Scenes:** the 323 validated 2021 products in the existing run records. All 323 were read and none failed. Transient truncated responses were retried.
- **Not an archive run:** it adds no scenes, composites or publication, and reuses the existing SCL masks. 2025 was not read.
- **Output:** windows in `data/interim/development_blue/` (git-ignored).

**Candidates frozen before any temporal result.** `scripts/illumination_candidates.py` derived thresholds from the development points only, using the same gap-midpoint rule as the frozen candidate. It wrote `outputs/review/illumination_candidates/candidates_v0.json`, SHA-256 `41b24974b4cca6f5f0ede718763a4ae60fd24b963ee510728aa082c0da90891d`. Later runs load that file and never refreeze. All candidates keep the frozen NDVI ≤ 0.2 and SWIR1 ≥ 0.08 terms.

| Candidate | Rule | Threshold | Development gap |
|---|---|---|---|
| `bg_cfactor` | brightness after the Roy et al. (2016) BRDF c-factor, normalised to nadir view and 30° solar zenith | 0.5116 | 0.030 (raw brightness: 0.057) |
| `bg_road_normalised` | brightness ÷ the scene's road-centreline factor | 0.5051, carried over | — (no road factor for the Batha development scene) |
| `red_blue_index` | (red − blue)/(red + blue) | 0.2833 | 0.080 |

- **Geometry for the c-factor:** sun and view angles come from the public catalogue. 2021 items from the older `sentinel-2-l2a` collection have no view angles, so for them the view is taken as nadir and flagged in `scene_geometry.json`.

**Development diagnostics** (30 segments × 2021Q1–Q4, 322 scenes). These are not accuracy results.

| | Brightness gap (frozen) | c-factor | Road-normalised | Red-blue |
|---|---|---|---|---|
| Mean mapped sand Q1–Q4 (%) | 69.1 / 75.1 / 73.8 / 67.6 | 73.3 / 56.7 / 59.5 / 72.8 | 15.6 / 16.6 / 24.2 / 31.1 | 66.3 / 62.1 / 63.0 / 66.2 |
| Seasonal amplitude (pp) | 7.5 | 16.6 | 15.5 | 4.3 |
| Single-scene sand vs solar zenith (Spearman) | −0.23 | +0.38 | +0.08 | +0.15 |
| Half-split p90 (pp) | 3.2 | 4.6 | 34.6 | 4.5 |
| Changes above pooled p90 (A) | 34% | 44% | 4% | 19% |
| Between-segment SD (pp) | 26.3 | 26.1 | 29.1 | 34.6 |
| Spatial agreement with frozen map (Spearman of segment means) | 1 | 0.95 | −0.03 | 0.52 |

The original rule is near 98% everywhere, with 91 of 120 segment-quarters at exactly 0% or 100%.

**Reading:**
- **The generic BRDF correction overcorrects.** Its factors are 1.049, 0.956, 0.971 and 1.054 for Q1–Q4, which reverses the seasonal pattern and more than doubles its amplitude. The global MODIS coefficients don't describe these desert surfaces, so the candidate is rejected as it stands. A desert-specific BRDF would need angular samples of known stable surfaces, which these data don't provide.
- **Road pixels are not a stable reference.** Their brightness falls steadily through the year (factor 1.07, 1.02, 0.94, 0.89) and follows solar zenith only weakly (−0.20). The normalised map is unstable (half-split p90 of 35 pp) and unrelated to the frozen map, so the candidate is rejected. Whether road pixels change through sand, maintenance or 10 m mixing is unknown.
- **The red-blue index is the only candidate worth evaluating further.** It cuts the seasonal amplitude from 7.5 to 4.3 pp and weakens the link to solar zenith. But:
  - its within-quarter repeatability is worse (p90 4.5 against 3.2 pp)
  - the remaining seasonal swing has the opposite sign, with less sand in Q2–Q3, consistent with summer aerosol affecting the blue band, though that is a hypothesis
  - it ranks segments quite differently from the frozen map (Spearman 0.52)

  Which spatial pattern is right can only be settled with independent labels. Flattening the seasonal curve alone is not evidence that it is better.
- **No candidate has shown that real sand-cover change is preserved.** Doing so needs dated before-and-after reference pairs at the same cells, which this project doesn't yet have.

**Proposed next steps, not done here:**
1. Build a separate development label set that excludes the six evaluation sites and 2025, using Farah's anchors or the sample's 2021–2024 segments. It should cover gravel, bright compact soil, shrub-dotted sand and sabkha on both roads. This development set must not be scored.
2. Refreeze `red_blue_index` (v1) on that set, and possibly a two-feature rule combining brightness and red-blue.
3. Score v1 and the frozen brightness gap once, on the fresh probability sample's selection-eligible cells (2021–2024).
4. Repeat these diagnostics on 2022–2024 and on Batha once Farah's composites and a B02 read for the Batha subset are available.

## 4. Representative validation sample

`scripts/representative_sample_plan.py` reviews the provisional design. It writes `representativeness/sample_plan.json` and `stage1_segments_roles.csv`, and does not redraw: the seed (20261215) and the 60 drawn segments are unchanged.

**Frame.** Only segments whose buffer one dated reference footprint covers are in the frame:
- Salwa: 63 of 153 segments (41%)
- Batha: 122 of 261 segments (47%)

Weighted accuracy from this sample therefore describes the frame, not every segment. The paper must say so. Alternatively, the frame can be widened to cells inside any dated footprint, which would need a cell-level first stage.

**Inclusion probabilities.** Stage-1 probabilities run from 0.25 to 0.57 on Salwa and 0.125 to 0.50 on Batha, and no segment is certain to be drawn. At stage 2, cells within each mapped class are drawn at random, so the overall probability is known for any mapper. The same sample can then score every candidate without bias, with segments treated as clusters.

**2025 must stay out of mapper selection.**
- **In the draw:** 14 of the 60 drawn segments have a 2025 reference date (Salwa 9, Batha 5).
- **Proposed handling:** these become a confirmatory set. They are labelled with the rest but scored only once, after the final mapper is frozen, so mapper selection uses the 2021–2024 segments only (Salwa 21, Batha 25, at most 460 cells).
- **The same problem already exists:** two of the six existing evaluation sites are dated 2025 (s0143, 2025-04-06; s0065, 2025-04-10). They hold 73 of the 185 technical labels.
- **Proposed rule:** report results with and without those two sites, and base any mapper choice on the 2021–2024 sites.

**Uncertain and unusable labels** are kept and reported as shares. Accuracy is given as bounds, counting them first as all correct and then as all wrong. The point estimate uses usable labels only, which assumes they are missing at random within each stratum; the report should state that assumption.

**Farah's 60 anchors.** The earlier plan removed anchor segments from the frame and redrew. That would leave the population near the anchors unsampled. Instead, anchor segments stay in the frame. Where a drawn segment has an anchor, its registration work is reused, and its cells are still drawn by stage 2, because the anchors are weather points, not reference cells. Run the script with `--anchors <csv>` once her file arrives.

**Workload, as maxima:**
- 60 site registrations, fewer where anchors overlap
- up to 600 cells per reviewer, 2 reviewers
- about 90 adjudications, assuming 15% disagreement

Time per cell and per registration hasn't been measured, so the pilot should record both.

**Status:** this is a proposal. The methods lead approves the frame statement, the confirmatory 2025 split and the anchor rule before any stage-2 cell is drawn.

## 5. Coverage rule: where the scene count applies

The candidate rule "at least 80% valid coverage and at least 4 valid scenes" can be read three ways. `scripts/pixel_observation_density.py` counts valid observations per buffer pixel from the SCL masks and evaluates each reading:

| Reading | Rule |
|---|---|
| Segment | ≥ 80% of buffer pixels valid in at least one scene, and ≥ 4 scenes with any valid buffer pixel |
| Pixel | ≥ 80% of buffer pixels each valid in at least 4 scenes |
| Strict | the pixel reading, and every catalogued scene validated |

**Proposed reading: pixel.** A segment can pass the segment reading while most of its pixels rest on one or two observations. The pixel reading guarantees that the median composite behind almost every pixel has at least four values. Strict is a sensitivity check.

**Salwa 2021** (612 segment-quarters): all three readings pass every segment-quarter. The median pixel has 16, 16, 18 and 17 valid observations in Q1–Q4, and no segment-quarter has fewer than 100% of pixels at four or more. The data therefore cannot separate the readings or the cutoffs. That needs the partial and failed quarters in Farah's finished archive, which the same command processes per corridor and quarter.

**Per segment, not per catalogue.** A Salwa quarter catalogues about 76 scenes, but each segment sees 16–18 because tiles and orbits differ. Scene counts must therefore be taken per segment, from valid pixels, never from the catalogue.

Outputs: `coverage_rule_assessment/pixel_density_ahsa_salwa_2021Q1_2021Q4.{csv,json}`.

The rule is not approved here.

## 6. Decisions for the team

None of these has been made here.

1. **Reviewer access to World Imagery:** confirm in writing for each reviewer, then name the two reviewers and the adjudicator. The live imagery currently matches all six registered captures.
2. **2025 and mapper selection:**
   - 2025-dated cells, including s0143 and s0065 (73 of the 185 technical labels), stay out of any mapper choice.
   - The 2025 part of the new sample is confirmatory only.
3. **Mapper direction:**
   - Keep the frozen brightness gap as primary.
   - Treat the red-blue index as the one illumination-robust candidate worth a separate development set, a v1 freeze and fresh evaluation.
   - Reject the c-factor and road-normalised candidates as they stand.
4. **Target definition:** decide whether a quarterly target from a fixed brightness threshold can be approved, given that most of its quarter-to-quarter change in Salwa 2021 follows a scene-wide brightness shift.
5. **Representative sample:** approve the frame statement (41% and 47% of segments), the confirmatory 2025 split and the anchor rule (keep anchor segments in the frame, reuse their registration).
6. **Coverage rule:** adopt the pixel reading (≥ 80% of buffer pixels with ≥ 4 valid observations) as the candidate, with the strict reading as a sensitivity check. Test it on Farah's partial quarters before approval.
7. **Esri imagery sharing between team devices:** still unconfirmed, so all exported Esri images stay excluded from transfers.

## 7. Commands to continue

```bash
# check that the live reference imagery is still the registered capture (day labelling starts and ends)
.venv/bin/python scripts/check_reference_currency.py
# rebuild the reviewer-only bundle
.venv/bin/python scripts/build_reviewer_bundle.py
# reconcile Farah's package with her inventory, then verify and dry-run import
.venv/bin/python scripts/artifact_transfer.py reconcile <package>/transfer_manifest.json primary_device_transfer_inventory.csv
.venv/bin/python scripts/artifact_transfer.py verify <package>/transfer_manifest.json --root <package>
.venv/bin/python scripts/artifact_transfer.py import <package>/transfer_manifest.json --from <package> --to . --dry-run
# sample plan with Farah's anchors marked (no redraw)
.venv/bin/python scripts/representative_sample_plan.py --anchors <anchors.csv>
# coverage readings on each finished corridor-quarter range
.venv/bin/python scripts/pixel_observation_density.py --corridor batha_haradh --quarters 2021Q1 2021Q2 2021Q3 2021Q4
# illumination candidates: blue windows for the development subset, then the diagnostics
.venv/bin/python scripts/development_blue_windows.py
.venv/bin/python scripts/illumination_candidates.py
```

To extend the illumination diagnostics to 2022–2024 or to Batha:
- add the quarters to `QUARTERS` in both scripts
- give Batha its own development subset, built by the same systematic rule, excluding s0030, s0065, s0236 and s0154

Don't read 2025 for development.

## 8. Addendum: response to the primary device (16 December, after `47cab98`)

**Transfer.** The two transfer archives, their manifests, the reviewer bundle and a `SHA256SUMS.txt` were uploaded to a private Google Drive folder owned by Batool, "MHEEL reference validation transfer 2026-12-16". The uploaded sizes match the local files. Batool shares the folder with Farah.

On Farah's device:
```bash
shasum -a 256 -c SHA256SUMS.txt
```
Then extract and verify as in section 7.

**Reviewer access.** `docs/reviewer_access_confirmation.md` is the sign-off form:
- terms checked
- online viewing only
- the currency check run on the first and last day
- reviewer and adjudicator names with independence checks
- a 20-cell pilot that records time per cell

Review starts when the methods lead signs it.

**B02.** `docs/b02_data_requirement.md` gives the exact specification and the size estimate:
- same products, grid, scaling and SCL mask as B04
- separate `<scene>.b02.npz` files, so verified windows keep their checksums
- AOT and B03 optional, for diagnostics
- three stages: development subsets here; evaluation scenes already have blue; production only if the candidate is chosen

**Separate development sites for red-blue v1.** `scripts/red_blue_development_sites.py` writes `red_blue_development/development_sites.{csv,json}`, seed 20261216.
- **Selected:** 10 sites per road, from screen candidates dated 2021–2024.
- **Excluded:** all previously used or screened segments, including the six evaluation sites, and the 60 stage-1 sample segments.
- **Selection pool:** 22 eligible on Salwa, 59 on Batha.
- **Salwa:** s0022, s0027, s0031, s0035, s0042, s0046, s0049, s0055, s0119, s0127.
- **Batha:** s0033, s0047, s0074, s0077, s0096, s0149, s0157, s0214, s0228, s0231.
- **Next:**
  1. Register each site and check its footprint, with `register_reference_site.py`.
  2. Label blind development cells that cover gravel, bright compact soil, shrub-dotted sand, sabkha and asphalt.
  3. Freeze red-blue v1 on those labels only.

These labels are development data and are never scored as evaluation.

**Not repeated.** The BRDF c-factor and road normalisation are not rerun without new evidence. The frozen brightness-gap mapper and the original rule are unchanged.

**Seasonal and coverage analysis.** No new finalized quarters have arrived on this device; Farah's branch carries code only. When they do, rerun these on each new quarter range:
- `temporal_reliability.py`
- `pixel_observation_density.py`
- `illumination_candidates.py`, after adding the quarters and reading B02 for the subset

**For Farah to check.** `origin/integration/reference-validation` adds two entries, `configs/configs` and `data/data`. They look like accidental self-links and should probably be removed before integration.

## 9. Addendum: primary-device import and the CDSE native request

**Primary-device package imported.**
- **The package:** `~/Downloads/primary_device_transfer.tar.gz`, 397,689 bytes, SHA-256 `b9734381797795a4e807fefb0c572ac61f6d42e1cc1bb0d7d8826ecf27155bde`.
- **Checks before import:** it was listed, then extracted into a scratch folder. It has no absolute paths, `..` entries or links, and holds 71 regular files including `manifest.json`.
- **Manifest count:** the manifest says `file_count` 83, but 13 paths are listed twice with identical size and checksum, so it describes 70 unique files. All 70 are present and match.
- **Excluded files:** `restricted_excluded` is 43. 83 + 43 matches the reported 126-file inventory, so the inventory also counts the duplicates. The package carries no list of the 43 excluded files, so they can't be reconciled path by path.
- **Import:** a dry run found 0 conflicts. All files were imported to their repository-relative paths and verified in place; the log is `outputs/transfer/import_log.jsonl`.
- **What arrived:**
  - the s0010 targeted two-class screen, including `final_blind_review.csv`
  - the s0020 and s0120 fresh assessments
  - the Salwa s0030 candidate packet
  - the Batha landmark and sand-front screens
  - the exploratory logistic model with its `run.json`
  - `data/raw/annotations/review_packets/`
- **Logistic model:** the file's SHA-256 (`07e37084…6b017b`) equals `pooled_model_sha256` in its `run.json`. It was not loaded.

**CDSE native product.** Farah asked for B04, B08 and B11 of product `8eccec5e-b636-4394-a876-fd626c2fb46b`.
- **Identity from the public catalogue:**
  - name `S2A_MSIL2A_20230701T071621_N0510_R006_T39RUJ_20240912T232057.SAFE`
  - processor version 05.10, Sentinel-2A, relative orbit 6, tile 39RUJ, acquisition 2023-07-01T07:16:21.024Z, online
- **Asset sizes from the node listing**, which match the request:
  - B04_10m: 114,272,532 bytes
  - B08_10m: 114,432,011 bytes
  - B11_20m: 30,065,359 bytes
  - MTD_MSIL2A.xml: 55,196 bytes
  - MTD_TL.xml: 463,028 bytes
- **Blocked:** file bodies return HTTP 401 without a login, and this device has no CDSE credentials (no `CDSE_USERNAME`, no Keychain item `mheel-cdse`).
- **Ready to run:** `scripts/fetch_native_product.py`, once this device's own account is configured. It:
  - refuses any catalogue mismatch
  - downloads only the listed assets, in 16 MiB ranged pieces that resume after a stall
  - checks size, JP2 signature, CRS, geotransform, resolution and the `PROCESSING_BASELINE` in the product metadata
  - writes `data/raw/satellite/odata/<UUID>/native_manifest.json` with per-file SHA-256

```bash
.venv/bin/python scripts/fetch_native_product.py 8eccec5e-b636-4394-a876-fd626c2fb46b \
  --name S2A_MSIL2A_20230701T071621_N0510_R006_T39RUJ_20240912T232057.SAFE \
  --baseline 05.10 --bands B04_10m B08_10m B11_20m
```
