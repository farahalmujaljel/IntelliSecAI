# MHEEL implementation status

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

## Verified blockers and scientific gates

- The two reported satellite cases did not have zero accepted scenes. Their scenes pass band, CRS, reflectance, SCL, hash, and pixel-coverage checks. Quarter acceptance is blocked because the current implementation requires every catalogued scene to be processed before declaring a composite complete.
- ERA5-Land is complete for Batha. Salwa s0151 is missing all 20 quarters because the provider response for 24.8 N, 50.8 E contained 219,120 non-finite required values; no interpolation was performed.
- Existing reference evidence is development-only and not independently approved. It contains 18 confirmed samples across two in-scope blocks (12 sand, 6 non-sand) plus 42 uncertain samples. The existing threshold rule failed all six confirmed non-sand cases. It cannot be frozen or approved from this evidence.
- No approved minimum-coverage rule, canonical quarterly sand-cover dataset, temporal-change validation, real forecasting panel, frozen chronological splits, research forecasting metrics, or research predictions exist yet.

## Next executable actions

1. Continue the resumable bounded Salwa Q3 and Batha Q4 batches, then define and validate an observation-sufficiency stopping rule so `complete` does not incorrectly mean catalog exhaustion.
2. Prepare and independently review a blinded, two-class annotation set spanning both corridors, multiple seasons/years, and difficult non-sand surfaces. Keep it separate from development data.
3. Retry or diagnose the ERA5 24.8 N, 50.8 E cell response without imputation.
4. Only after reference evaluation and coverage sensitivity: freeze the mapping model, generate targets, validate changes, assemble the leakage-safe panel, and run research forecasting experiments.

