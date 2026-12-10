# Runbook

All commands run from the repository root. Outputs are atomic, and source data are never modified.

## Input placement

Place authorized, traceable inputs under:

- `data/raw/roads/`: approved KML/KMZ/GeoPackage and attribute tables from Drive. Retain original names.
- `data/raw/satellite/`: Sentinel-2 L2A products or auditable references and metadata.
- `data/raw/weather/`: ERA5-Land hourly point time-series files plus request payloads and response metadata.
- `data/raw/annotations/`: dated development and independent assessment labels.

Do not commit restricted or large raw data. Record Drive IDs/provider IDs and checksums in sidecar metadata. The authoritative weather dataset identifier is `reanalysis-era5-land-timeseries`; the period is 2021-01-01 through 2025-12-31 inclusive in UTC.

## Execution

1. Create the environment and install `.[all]`.
2. Run `mheel inventory`. Review `outputs/inventory/report.json` and the corridor-quarter matrix.
3. Geometry processing must preserve raw fields and export a source-to-normalized crosswalk before segmentation. Use a locally appropriate projected CRS for 1 km segmentation and 200 m each-side buffers; record CRS and tolerances.
4. Satellite processing must store scene IDs, timestamps, SCL policy, reflectance metadata, valid area, overlap handling and quarterly source membership. Freeze mapping and coverage rules only after development evidence review.
5. Build `data/processed/panel.csv` using the data dictionary. Run `mheel validate-panel`; do not continue after errors.
6. Run `mheel split`, freeze its manifest, then run `mheel evaluate`. Current stdlib execution provides persistence and seasonal-naïve baselines. Linear regression and matched XGBoost weather ablation require the optional model environment and frozen features.
7. Execute tests with `python -m unittest discover -s tests -v` even when third-party packages are unavailable.

## Resume behavior

Each command reads immutable inputs and replaces only its named output atomically. Cache keys for future raster/weather stages must include input hashes, configuration version, mapping target version and code revision. Never mix target versions in one experiment.

## Status language

- **Implemented:** code path exists and has targeted tests.
- **Smoke-tested:** executed only on controlled fixtures or a small accessible subset.
- **Pilot-run:** executed end-to-end on identified real source inputs.
- **Verified full real data:** all eligible real inputs processed and independently rerun.

