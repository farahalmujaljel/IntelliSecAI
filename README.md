# MHEEL IntelliSecAI sand-cover forecasting

MHEEL is a reproducible Python pipeline for quarter-ahead forecasting of mapped
sand cover along two Saudi road corridors (2021–2025): Al-Ahsa–Salwa and
Al-Batha–Haradh. It keeps verified real
observations separate from synthetic fixtures and never converts unavailable or
low-coverage observations to zero.

The IntelliSecAI 2027 paper uses `configs/paper_2027.json`, which is also the
CLI default. The broader MHEEL graduation-project geometry and
`configs/project.json` retain Al-Ahsa–Riyadh and Abqaiq–Salasil for later work.

## Current paper status — frozen preliminary evidence (15 December 2026)

The research-development cycle is frozen. The authoritative current evidence package is
[`outputs/paper_2027/manuscript_evidence/README.md`](outputs/paper_2027/manuscript_evidence/README.md).

The completed preliminary forecasting evidence is **Salwa-only** and uses
provisional satellite-derived targets: 2,512 provisional targets, 891 eligible
pairs, 778 training observations through 2022, and 113 chronological validation
observations in 2023 Q1. Seasonal-satellite OLS achieved MAE 3.63 percentage
points, RMSE 5.52 percentage points, and R² 0.943 on that development cohort.
These results are not independently validated operational forecasting.

The complete model table, predictions, dataset summary, feature dictionary,
claim traceability, limitations, backlog, and reproducibility hashes are in the
manuscript evidence package. The IEEE-specific file/result/figure guidance is
in [`docs/IEEE_EVIDENCE_GUIDE.md`](docs/IEEE_EVIDENCE_GUIDE.md).

Only the verified study-area PDF/SVG is currently exported as a manuscript
figure. Other requested plots are listed as pending in
`outputs/paper_2027/manuscript_evidence/figures/FIGURE_REGISTER.csv`; no
unsupported map or prediction example was fabricated.

The two-corridor 414-segment inventory, full archive, approved mapping,
independent human validation, Batha forecasting, 2024 validation, and sealed
2025 testing remain deferred to the second semester. The final evaluation
protocol was not modified.

## Historical pre-freeze status (13 December 2026)

- The verified paper geometry contains 414 approximately 1 km segments:
  153 on Al-Ahsa–Salwa (152.7227 km) and 261 on Al-Batha–Haradh
  (260.6728 km), totaling 413.3955 km. Terminal segments are retained and each
  segment has a flat-ended 200 m buffer on each side.
- The geometry, provider inventory/access checks, resumable weather and
  satellite archive paths, target/panel builders, temporal splits, baselines,
  modeling, and reporting paths are implemented.
- The credential-free synthetic experiment and automated tests are verified.
  Synthetic outputs are marked `synthetic_fixture_not_research`.
- Real weather pilot acquisition is verified. Satellite archive processing and
  exploratory outputs are active and remain provisional.
- Sentinel-2 catalogue coverage exists for all 414 segments in all 20 quarters
  from 2021Q1 through 2025Q4 (3,215 catalogue acquisitions summed across the
  two corridor-quarter inventories). Pixel processing is complete for
  Al-Ahsa–Salwa s0001 in 2021Q1 (29/29 validated scenes) and 2021Q2 (35/35),
  both with full observed buffer coverage. The bounded 2021Q3 writer is
  resumable and active; there is not yet a complete three-quarter
  lag/issue/target sequence.
- ERA5-Land is complete for all 5,220 Batha–Haradh segment-quarters and for
  3,040 of 3,060 Salwa segment-quarters. The recovered CDS response for Salwa
  s0151's 24.8°N, 50.8°E grid cell contains only non-finite values for all five
  variables, so those 20 rows remain explicitly excluded.
- The verified development table has 18 labels (12 sand, 6 non-sand) across
  Salwa s0050 and Batha–Haradh s0154, but the mapping rule is not frozen. No
  unused active-corridor site with independently verified two-class labels is
  yet available. Batha–Haradh s0150 is diagnostic only; Riyadh is outside this
  paper.
- Usable paper target segments, model-evaluation segments, and eligible
  chronological forecast rows are therefore all zero (zero for every possible
  target period from 2021Q2 through 2025Q4). No real forecasting
  model, predictions, or performance metrics are claimed.

Detailed evidence and current gates are in
[the two-corridor readiness audit](docs/paper_2027_readiness.md),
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
.venv/bin/mheel synthetic-experiment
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
.\.venv\Scripts\mheel.exe synthetic-experiment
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
.venv/bin/mheel access-check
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

After placing approved inputs, run the paper workflow in order. The explicit
config makes the scope auditable even though it is the CLI default:

```bash
.venv/bin/python scripts/verify_study_geometry.py --config configs/paper_2027.json
.venv/bin/mheel --config configs/paper_2027.json inventory
.venv/bin/mheel --config configs/paper_2027.json satellite-archive-inventory
.venv/bin/mheel --config configs/paper_2027.json weather-plan
.venv/bin/mheel --config configs/paper_2027.json weather-archive --snapshot
.venv/bin/python scripts/check_sand_development.py
.venv/bin/mheel --config configs/paper_2027.json paper-audit
.venv/bin/mheel --config configs/paper_2027.json build-targets
.venv/bin/mheel --config configs/paper_2027.json build-panel
.venv/bin/mheel --config configs/paper_2027.json validate-panel
.venv/bin/mheel --config configs/paper_2027.json split
.venv/bin/mheel --config configs/paper_2027.json research-experiment
```

The last five commands are expected to stop until a mapping method, independent
two-class assessment, coverage threshold, and consecutive quarterly composites
are approved. Exploratory or synthetic results are not paper results.

Research artifacts remain under ignored `data/processed/` and `outputs/` paths.
Geometry QA and the paper map are written to
`outputs/qa/paper_study_geometry_verification.json` and
`outputs/qa/paper_study_area.pdf`. Development comparisons are under
`outputs/review/sand_mapping_cross_corridor_followup/exploratory_logistic/`.
The 8,280-row readiness manifest and exact resume state are written to
`outputs/paper_2027/segment_quarter_audit.csv` and
`outputs/paper_2027/resume_status.json`.
When supported, canonical targets, panel, primary chronological splits,
supplementary corridor-holdout splits, models, predictions, and
metrics are written under `data/processed/targets.csv`,
`data/processed/panel.csv`, `outputs/splits/`, `outputs/models/`, and
`outputs/results/`.

Resume the active Salwa sequence with:

```bash
.venv/bin/mheel --config configs/paper_2027.json satellite-archive-batch ahsa_salwa 2021Q3 --stage-mib 400 --segments 1
```

The command reuses verified crops, holds one writer lock and stages at most
400 MiB of native data. Do not start a second writer for the same cohort.
Downstream commands stop when real inputs are unavailable and do not manufacture
observations. Full operational and resume commands are in
[the runbook](docs/runbook.md); methods and limitations are in
[docs/methods_and_limitations.md](docs/methods_and_limitations.md). The
manuscript is maintained separately from repository publication work.

