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

1. Create the environment and install `.[all] cdsapi pystac-client planetary-computer`.
2. Run `.venv/bin/mheel --config configs/project.json import-roads`. It reads the four approved KMZs in `data/raw/roads`, preserves source layers, and writes `data/processed/geometry.gpkg`, the crosswalk, provenance and QA.
3. Run `.venv/bin/mheel --config configs/project.json inventory`. Review `outputs/inventory/report.json` and the corridor-quarter matrix.
4. Run `.venv/bin/mheel --config configs/project.json satellite-inventory` to refresh official CDSE L2A metadata and the human review packet. Pixel assets require authorized CDSE S3/OData credentials.
5. Run `.venv/bin/mheel --config configs/project.json access-check`. It retrieves at most 1 KiB from each required CDSE band and one day from the single CDS pilot cell only when credentials are present. Sanitized outcomes are written separately to `outputs/access/cdse.json` and `outputs/access/cds.json`.
6. Run `.venv/bin/mheel --config configs/project.json weather-plan`. To retrieve, first log into CDS, accept the `reanalysis-era5-land-timeseries` terms, configure `CDSAPI_KEY` or `~/.cdsapirc`, then run `weather-retrieve`.
7. Satellite processing stores scene IDs, timestamps, SCL policy, reflectance metadata, valid area, overlap handling and quarterly source membership. Freeze mapping and coverage rules only after development evidence review.
8. Build `data/processed/panel.csv` using the data dictionary. Run `validate-panel`; do not continue after errors. Run `split`, freeze its manifest, then run `evaluate` for the dependency-free baselines.
9. Run `synthetic-experiment` to verify linear regression, XGBoost sand/season, matched weather ablation and reporting. Never move those outputs into research results.
10. Execute tests with `.venv/bin/python -m pytest -q`.

## Current exact access actions

- CDS: sign in at the CDS, accept the terms for `reanalysis-era5-land-timeseries`, and place the personal access token in `CDSAPI_KEY` or `~/.cdsapirc` (`url: https://cds.climate.copernicus.eu/api`).
- Sentinel-2 pixels: configure an approved Copernicus Data Space download method. The official STAC returns `s3://eodata/...` assets; authenticated CDSE S3 credentials or an approved token-based download provider is required. Metadata search itself is public and already works.
- Reference evidence: assign and complete `data/raw/annotations/review_packets/pilot_reference_review_packet.csv`, keeping assessment samples separate before freezing the mapping rule.

## Exact resume commands

After configuring either provider, rerun the independent checks:

```bash
.venv/bin/mheel --config configs/project.json access-check
```

After CDS reports `sample_verified`:

```bash
.venv/bin/mheel --config configs/project.json weather-retrieve
```

The current `weather-retrieve` command retrieves the bounded seven-cell 2024 Q1–Q2 pilot manifest. Do not run it until the one-day check passes. Sentinel window processing must not begin until `outputs/access/cdse.json` reports `sample_verified`. After provider retrievals, complete and adjudicate the reference packet before freezing the rule or reporting the persistence pilot.

## Resume behavior

Each command reads immutable inputs and replaces only its named output atomically. Cache keys for future raster/weather stages must include input hashes, configuration version, mapping target version and code revision. Never mix target versions in one experiment.

## Status language

- **Implemented:** code path exists and has targeted tests.
- **Smoke-tested:** executed only on controlled fixtures or a small accessible subset.
- **Pilot-run:** executed end-to-end on identified real source inputs.
- **Verified full real data:** all eligible real inputs processed and independently rerun.

