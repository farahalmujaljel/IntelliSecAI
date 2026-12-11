# Execution status — 11 December 2026

This update extends, and does not replace, the 10 December execution history in `docs/execution_status_2026-12-10.md`.

## Real CDS access and validation

CDS API access is configured and the existing immutable sample at `data/raw/weather/access_check/era5land_20240101_25.9_49.7.zip` was revalidated without another provider request. Its SHA-256 remains `ea34870cee0b97735e94b358d38ce968758e17267b3869ef07f1d41dec8848be`.

The three real NetCDF members expose `valid_time`, not `time`. The corrected shared validator normalizes either coordinate name to internal `time` while retaining the source-coordinate audit. It verified 24 consecutive unique UTC hours from 2024-01-01 00:00 through 23:00, the requested 25.9 N/49.7 E point, all five required variables, temporal alignment, and 120 finite values with zero missing or non-finite values. `outputs/access/cds.json` now reports `sample_verified` from calculated evidence.

The former report showed zero hours because provider-access code inspected only `time` and then assigned `sample_verified` regardless of whether any timestamps were found. The strict gate now rejects missing/empty time, incomplete or out-of-period hours, duplicates, ordering gaps, cross-variable misalignment, missing variables, coordinate mismatch, and missing/non-finite values. The same validator is invoked by the bounded pilot retrieval path.

## Bounded pilot weather acquisition

The configured pilot remains Abqaiq–Salasil, 47 road segments, seven ERA5-Land 0.1-degree cells, and 2024-01-01 through 2024-06-30. The existing seven-request `weather-retrieve` acquisition completed; no broader period or corridor was introduced. All seven real cell artifacts passed validation with 4,368 consecutive unique UTC hours per cell, 21,840 finite weather values per cell, zero missing/non-finite values, and aligned timestamps from 2024-01-01 00:00 through 2024-06-30 23:00. The report and per-artifact hashes are recorded in `outputs/weather/retrieval_report.json`.

The authoritative time-series product documentation identifies total precipitation (`tp`, metres) as de-accumulated to hourly resolution. Therefore rainfall aggregation sums the validated hourly depths and must not de-accumulate them again. Response units and metadata remain audit requirements.

The next dependency-ready weather implementation stage is deterministic feature aggregation over these validated hourly inputs and joining the seven cells to the 47 pilot segments using the existing segment-grid lookup. That stage has not yet been run or claimed complete.

## Still blocked or unclaimed

CDSE remains `blocked_missing_credentials`; no Sentinel-2 pixel access or real satellite mapping is claimed. Human mapping labels are still missing, the sand rule remains provisional, and there are no real forecasting or model-performance results. Synthetic fixture results remain isolated under `outputs/synthetic/` and are not real observations.
