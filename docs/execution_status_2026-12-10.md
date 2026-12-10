# Execution status — 10 December 2026

## Real sources recovered

The connected approved Drive folder `1Dw_tmiDAKgBzWXGghc6wnmp6Uu7-aFE8` contained four KMZs and no nested folders. Exact file IDs and SHA-256 hashes are recorded in `data/processed/road_source_provenance.json`. The files provide one centerline and one existing 2 km study-area polygon per corridor, with placemark names but no ExtendedData attributes.

Road import retained all eight source features and derived 789 approximately 1 km segments plus flat-ended 200 m each-side buffers in EPSG:32639: Abqaiq–Salasil 47, Al-Ahsa–Riyadh 328, Al-Ahsa–Salwa 153, and Al-Batha–Haradh 261. Four terminal segments are shorter than 1 km.

The official Copernicus Data Space STAC catalogue returned 53 real Sentinel-2 L2A scenes intersecting `abqaiq_salasil-s0001` for 2024 Q1–Q2 under a 30% catalogue cloud filter. Those adjacent quarters and the shortest corridor were selected to bound the pilot. A two-row reference review packet identifies the lowest catalogue-cloud scene in each quarter.

## Access-blocked real stages

- ERA5-Land: 789 midpoints map to 91 expected 0.1° cells; the bounded pilot corridor uses seven. Retrieval did not run because no `CDSAPI_KEY` or `~/.cdsapirc` exists. A human must log in, accept the dataset terms, and configure the token.
- Sentinel-2 pixels: CDSE STAC metadata is accessible, but the required B04, B08, B11 and SCL assets resolve to authenticated `s3://eodata/...` paths. Configure approved CDSE S3/token access before transfer.
- Mapping validation: the packet requires human/reference labels. The rule remains provisional, so no research target or forecast score exists.

## Fixture-verified implementation

SCL masking, median compositing, provisional sand/non-sand/unknown mapping, area accounting, hourly weather audit and aggregation, exact-quarter/cutoff validation, LOCO folds, persistence, seasonal naïve, linear regression, XGBoost sand/season, matched XGBoost weather ablation, metrics, high-error exports, tables and figures are implemented. Synthetic outputs are isolated under `outputs/synthetic/` and carry explicit non-research labels. All 12 tests passed.

No real end-to-end pilot is claimed: real geometry and real scene metadata ran, but weather responses, pixel bands and human reference evidence remain unavailable.
