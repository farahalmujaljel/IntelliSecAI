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
5. Run `.venv/bin/mheel --config configs/project.json access-check`. It retrieves at most 1 KiB from each required CDSE band and one day from the single CDS pilot cell only when credentials are present. Existing weather artifacts are reused. A CDS sample passes only when all five variables, requested coordinates, every expected UTC hour, unique/continuous/aligned timestamps, and finite values validate. Both provider `time` and `valid_time` coordinates are normalized internally to `time`; source names remain in the audit. Sanitized outcomes are written separately to `outputs/access/cdse.json` and `outputs/access/cds.json`.
6. Run `.venv/bin/mheel --config configs/project.json weather-plan`. To retrieve, first log into CDS, accept the `reanalysis-era5-land-timeseries` terms, configure `CDSAPI_KEY` or `~/.cdsapirc`, then run `weather-retrieve`. Every downloaded cell is passed through the same strict validator before the retrieval report can say `retrieved_and_validated`; invalid raw artifacts are retained for diagnosis and are never silently filled or truncated.
7. Satellite processing stores scene IDs, timestamps, SCL policy, reflectance metadata, valid area, overlap handling and quarterly source membership. Freeze mapping and coverage rules only after development evidence review.
8. Build `data/processed/panel.csv` using the data dictionary. Run `validate-panel`; do not continue after errors. Run `split`, freeze its manifest, then run `evaluate` for the dependency-free baselines.
9. Run `synthetic-experiment` to verify linear regression, XGBoost sand/season, matched weather ablation and reporting. Never move those outputs into research results.
10. Execute tests with `.venv/bin/python -m pytest -q`.

## Current exact access actions

The current configuration selects CDSE OData. Run `.venv/bin/mheel access-check` in a local terminal and enter the CDSE username and password at the prompts. For longer runs, create a generic password in macOS Keychain Access with service name `mheel-cdse` and the CDSE username as the account. Set `CDSE_USERNAME` to that account before running the command. Select `s3` in `sources.cdse_backend` only when using the separate S3 backend.

An OData range probe checks access and JP2 signatures. Raster validation requires decoding native JP2 files and reading the associated L2A metadata. OData Nodes supports downloading individual files. The probe's HTTP byte ranges refer to file offsets. Crop geographic windows after decoding with a geospatial raster reader. See the [CDSE OData documentation](https://documentation.dataspace.copernicus.eu/APIs/OData.html).

After the OData probe passes, run `.venv/bin/mheel satellite-review` to build the Q1–Q2 review exports for the first pilot segment. Native files are cached by product UUID. See `outputs/satellite/reference_review/` for the scene audit, coverage, reflectance GeoTIFFs and PNGs. The false-color channels are SWIR, NIR and red. On the provisional mapping PNG, tan indicates sand, blue indicates non-sand and gray indicates unknown within the buffer.

- CDS: configured and one-day real sample verified on 11 December 2026. The bounded seven-cell 2024 Q1–Q2 retrieval is dependency-ready.
- Sentinel-2 pixels: configure an approved Copernicus Data Space download method. The official STAC returns `s3://eodata/...` assets; authenticated CDSE S3 credentials or an approved token-based download provider is required. Metadata search itself is public and already works.
- Reference evidence: assign and complete `data/raw/annotations/review_packets/pilot_reference_review_packet.csv`, keeping assessment samples separate before freezing the mapping rule.

## Exact resume commands

After configuring either provider, rerun the independent checks:

```bash
.venv/bin/mheel --config configs/project.json access-check
```

CDS reports `sample_verified`, and the bounded pilot acquisition completed on 11 December 2026. This command safely reuses and revalidates the existing cell artifacts:

```bash
.venv/bin/mheel --config configs/project.json weather-retrieve
```

The current `weather-retrieve` command retrieves the bounded seven-cell 2024 Q1–Q2 pilot manifest and strictly audits every response. For this time-series product, `tp` is an hourly de-accumulated depth in metres, so period rainfall is the sum of hourly values; do not apply another de-accumulation. Sentinel window processing must not begin until `outputs/access/cdse.json` reports `sample_verified`. After provider retrievals, complete and adjudicate the reference packet before freezing the rule or reporting the persistence pilot.

## Resume behavior

`scripts/rank_paper_archive.py` also writes `archive_quarter_bundles.csv`. Each bundle groups exact missing-quarter sets by development or held-out road, target split, and supporting segment IDs. The counts assume all listed gaps are filled for those segments. A bounded one-segment run contributes only its selected segment. The queued Salwa s0001 2021Q4 job follows the Batha s0001 Q4–Q2 sequence at the shared writer boundary.

After refreshing the paper audit, run `.venv/bin/python scripts/rank_paper_archive.py` to regenerate `outputs/paper_2027/archive_batch_priority.csv`. It ranks corridor-quarter jobs by how many distinct segments and exact three-quarter sequences they could unlock, grouped by target split. Counts assume a whole batch completes and issue-quarter weather is available. Scientific target approval is a separate gate.

For the active paper queue, use `configs/paper_2027.json`. Check the writer lock and run `.venv/bin/python scripts/audit_salwa_q3_live.py` to count validated crop pairs. Use the source manifest and its GeoTIFF checksum to count scenes in the published composite. These counts can differ while the writer is active. After publication, rerun `paper-audit` and reconcile the expected scene inventory before reporting completion.

While the archive downloader is active, run `mheel weather-archive --snapshot` to validate completed cached files and refresh a separate coverage report. This mode makes zero remote requests and writes only the separate archive output under `outputs/weather/snapshot/`. After acquisition ends, run `mheel weather-archive` to rebuild the main report and features with the current schema.

Run `mheel weather-aggregate` to rebuild `data/processed/weather.csv` from verified pilot archives. Join on corridor, segment and issue quarter. The Q1 issue uses timestamps through March 31 at 23:00 UTC. The Q2 rows are for the Q2 issue. Both use the retrospective availability assumption in the project configuration.

Run `mheel weather-archive --limit 10` repeatedly for the four-corridor archive. The limit caps new CDS requests per run. Completed downloads are validated again on each run and the seven pilot inputs are reused for their covered dates. Omit the limit flag to rebuild coverage offline. Exit code 2 indicates remaining missing or failed batches. Review `outputs/weather/archive_report.json` and `outputs/weather/archive_coverage.csv`. Full-study features are written to `data/processed/weather_archive.csv`.

Each command reads immutable inputs and replaces only its named output atomically. Cache keys for future raster/weather stages must include input hashes, configuration version, mapping target version and code revision. Never mix target versions in one experiment.

## Status language

- **Implemented:** code path exists and has targeted tests.
- **Smoke-tested:** executed only on controlled fixtures or a small accessible subset.
- **Pilot-run:** executed end-to-end on identified real source inputs.
- **Verified full real data:** all eligible real inputs processed and independently rerun.

