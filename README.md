# MHEEL sand-cover forecasting

Reproducible pipeline for quarter-ahead forecasting of mapped sand cover along four Saudi road corridors (2021–2025). The repository intentionally separates verified real observations from test fixtures and never converts unavailable or low-coverage observations to zero.

## Start

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[all]'
.venv/bin/mheel inventory --config configs/project.json
.venv/bin/mheel validate-panel --config configs/project.json
.venv/bin/mheel split --config configs/project.json
.venv/bin/mheel evaluate --config configs/project.json
.venv/bin/python -m pytest
```

Run commands in order. Each writes an atomic JSON/CSV artifact beneath `outputs/`. With no source data, `inventory` succeeds and records the exact missing scope; downstream commands stop with a nonzero status and do not manufacture observations.

See [docs/runbook.md](docs/runbook.md), [docs/methods_and_limitations.md](docs/methods_and_limitations.md), and [docs/traceability.csv](docs/traceability.csv).

