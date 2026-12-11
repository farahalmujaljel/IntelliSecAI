# MHEEL IntelliSecAI sand-cover forecasting

MHEEL is a reproducible Python pipeline for quarter-ahead forecasting of mapped
sand cover along four Saudi road corridors (2021–2025). It keeps verified real
observations separate from synthetic fixtures and never converts unavailable or
low-coverage observations to zero.

## Project status (11 December 2026)

- The geometry, provider inventory/access checks, resumable weather and
  satellite archive paths, target/panel builders, temporal splits, baselines,
  modeling, and reporting paths are implemented.
- The credential-free synthetic experiment and automated tests are verified.
  Synthetic outputs are marked `synthetic_fixture_not_research`.
- Real weather pilot acquisition is verified. Satellite archive processing and
  exploratory outputs are active and remain provisional.
- The mapping rule is not frozen, reference labels are incomplete, and full
  real-data model training/evaluation is not yet claimed.

Detailed evidence and current gates are in
[the execution status](docs/execution_status_2026-12-11.md),
[technical evidence index](docs/technical_evidence_index.md), and
[study checklist](docs/study_execution_checklist.md).

## Supported environment

Python 3.11–3.14 is declared; the pinned environment in
`requirements-lock.txt` was tested on macOS with Python 3.13. The repository's
pure fixture flow does not require GDAL command-line tools. Rasterio, Pyogrio,
GeoPandas, and Shapely install their native libraries from wheels on supported
macOS and Windows Python versions. If a wheel is unavailable for a platform,
install GDAL/PROJ through Conda-forge before installing MHEEL; that fallback has
not been verified in this repository.

### macOS/Linux

```bash
git clone <PRIVATE_REPOSITORY_URL>
cd MHEEL-IntelliSecAI
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[all]'
.venv/bin/mheel --help
.venv/bin/python -m pytest -q
.venv/bin/mheel --config configs/project.json synthetic-experiment
test -f outputs/synthetic/results/experiment_report.json
```

### Windows PowerShell

```powershell
git clone <PRIVATE_REPOSITORY_URL>
Set-Location MHEEL-IntelliSecAI
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[all]"
.\.venv\Scripts\mheel.exe --help
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\mheel.exe --config configs/project.json synthetic-experiment
Test-Path outputs\synthetic\results\experiment_report.json
```

The Windows commands are documented from the same package/CLI contract but
were not executed during this publication. For an exact reproduction of the
verified macOS environment, use `python -m pip install -r requirements-lock.txt`
before `python -m pip install --no-deps -e .`.

## Local provider configuration

Never commit provider configuration, passwords, tokens, AWS profiles, or
Keychain exports. They are ignored by this repository.

- **CDSE OData:** create a Copernicus Data Space account, set only
  `CDSE_USERNAME` in the shell, and enter the password when prompted. On macOS,
  an optional Keychain generic password may use service `mheel-cdse` and the
  username as its account. See the official
  [CDSE OData documentation](https://documentation.dataspace.copernicus.eu/APIs/OData.html).
- **CDSE S3 (optional backend):** set `sources.cdse_backend` to `s3` in a local
  copy of the config and use a standard local AWS profile or the
  `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` environment variables.
- **CDS:** accept the ERA5-Land time-series dataset terms and configure either
  `CDSAPI_KEY=<personal-access-token>` in the shell or an untracked
  `~/.cdsapirc`. See the official
  [CDS API setup guide](https://cds.climate.copernicus.eu/how-to-api).

Validate each provider with:

```bash
.venv/bin/mheel --config configs/project.json access-check
```

The generated access reports are sanitized; credentials are never research
inputs or repository artifacts.

## Approved inputs and storage

Large or restricted data, model artifacts, and predictions belong in approved
project storage, not Git. Obtain the approved road files from the Drive folder
identified by `sources.roads_drive_folder_url` in `configs/project.json` (access
is controlled by the project owner). Satellite data come from Copernicus Data
Space Sentinel-2 L2A; weather data come from CDS
`reanalysis-era5-land-timeseries`. Human reference labels must follow
[the annotation guide](docs/annotation_guide.md).

Mount or copy authorized inputs into this untracked layout:

```text
data/raw/
├── roads/          # approved KMZ/GeoPackage files
├── satellite/      # native L2A products or auditable references
├── weather/        # CDS responses plus request metadata
└── annotations/    # dated development/assessment labels
```

Every ingested item must have provenance recording the source/provider ID,
source URL or approved storage ID, retrieval time in UTC, license/access class,
original filename, byte size, and SHA-256 checksum. Provider request payloads,
scene IDs, timestamps, band/SCL policy, coverage, and derived-artifact checksums
must remain with the corresponding local artifact. See
[the runbook](docs/runbook.md) and [archive manifest](docs/archive_manifest.md).

## Research workflow

After placing approved inputs, run the applicable commands in order:

```bash
.venv/bin/mheel --config configs/project.json import-roads
.venv/bin/mheel --config configs/project.json inventory
.venv/bin/mheel --config configs/project.json satellite-inventory
.venv/bin/mheel --config configs/project.json weather-plan
.venv/bin/mheel --config configs/project.json access-check
.venv/bin/mheel --config configs/project.json validate-panel
.venv/bin/mheel --config configs/project.json split
.venv/bin/mheel --config configs/project.json evaluate
```

Research artifacts remain under ignored `data/processed/` and `outputs/` paths.
Downstream commands stop when real inputs are unavailable and do not manufacture
observations. Full operational and resume commands are in
[the runbook](docs/runbook.md); methods and limitations are in
[docs/methods_and_limitations.md](docs/methods_and_limitations.md). The
manuscript is maintained separately from repository publication work.

