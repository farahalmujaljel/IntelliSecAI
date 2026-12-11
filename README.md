# MHEEL sand-cover forecasting

Reproducible pipeline for quarter-ahead forecasting of mapped sand cover along four Saudi road corridors (2021–2025). The repository intentionally separates verified real observations from test fixtures and never converts unavailable or low-coverage observations to zero.

## Start

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[all]'
.venv/bin/mheel --config configs/project.json import-roads
.venv/bin/mheel --config configs/project.json inventory
.venv/bin/mheel --config configs/project.json satellite-inventory
.venv/bin/mheel --config configs/project.json weather-plan
.venv/bin/mheel --config configs/project.json access-check
.venv/bin/mheel --config configs/project.json synthetic-experiment
.venv/bin/mheel --config configs/project.json validate-panel
.venv/bin/mheel --config configs/project.json split
.venv/bin/mheel --config configs/project.json evaluate
.venv/bin/python -m pytest
```

Run commands in order. Research artifacts remain under `data/processed/` and ordinary `outputs/`; fixture artifacts are isolated under `outputs/synthetic/` and marked `synthetic_fixture_not_research`. Downstream research commands stop when real inputs are unavailable and do not manufacture observations.

See [docs/runbook.md](docs/runbook.md), [docs/methods_and_limitations.md](docs/methods_and_limitations.md), and [docs/traceability.csv](docs/traceability.csv).

Current research gates and resume commands are tracked in the [study execution checklist](docs/study_execution_checklist.md). The [manuscript source](docs/manuscript.tex) records the methods and available evidence while evaluation is pending.

