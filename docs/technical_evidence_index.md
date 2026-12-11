# Technical evidence index

| Evidence | Artifact and command | Units and denominator |
|---|---|---|
| Approved geometry and study map | `outputs/qa/study_geometry_verification.json`, `study_area.svg` and `study_area.pdf`. Run `scripts/verify_study_geometry.py` with the project Python. | Four source KMZs, 789 buffers, UTM zone 39N metres. |
| Validated weather coverage | `outputs/weather/snapshot/archive_quarter_coverage.csv` and `archive_report.json`. Run `mheel weather-archive --snapshot`. | Available segments out of approved segments by corridor-quarter. Archive target is 15,780 rows. |
| Imagery catalogue coverage | `outputs/satellite/archive_inventory/`. Run `mheel satellite-archive-inventory`. | Unique footprint-intersecting scenes and segments by corridor-quarter after the configured catalogue cloud filter. Raster validity is assessed separately. |
| Native imagery and pilot composites | `outputs/satellite/reference_review/scene_audit.json`, GeoTIFFs, PNGs and `coverage.csv`. Run `mheel satellite-review` after the current writer exits. | BOA reflectance and valid 10 m grid-cell counts inside the 200 m buffer. |
| Pilot reference anchors | `outputs/satellite/reference_review/pilot_review_samples.csv`. Run `scripts/build_pilot_reference_packet.py` with the project Python. | Pixel centres sampled from the published composites. Each sample includes the composite hash, location and quarter. One segment group for development internal review. |
| Exploratory pilot persistence | `outputs/exploratory/abqaiq_persistence_2024/`. Run `mheel pilot-forecast` after both quarter inputs are published. The optional `mheel satellite-review --quick-q2` uses the designated Q2 reference scene in a separate directory. | Provisional mapped fraction in percent of valid buffer area. Differences are percentage points. The single-scene pair has limited temporal coverage. |
| Real forecast outputs | `outputs/research/`, pending approved target evidence and a validated panel. Run `mheel build-panel` then `mheel research-experiment`. | Predictions and errors in percentage points. The frozen manifest records panel and split hashes and selected settings. |
| Fixture model and prediction replay | `outputs/synthetic/results/`. Run `mheel synthetic-experiment`, then `scripts/verify_saved_experiment.py` with the result directory, fixture panel and fixture split CSV. | Serialized pipelines have per-file hashes. Replay compares fitted model predictions to the CSV within 0.000001 percentage points. |

## Human target handoff

Use the [annotation guide](annotation_guide.md). Return a reviewed CSV with sample ID, group, split, dated reference source, evidence type, label, confidence and annotator. Stage it with `.venv/bin/python scripts/import_reference_labels.py REVIEWED.csv outputs/qa/reference_development`. Reserve independent groups for assessment. The team must approve the mapping version and minimum coverage after reviewing development evidence. The approved target table uses `corridor_id`, `segment_id`, `quarter`, `target_version`, `latest_observation_utc`, `sand_percent`, `valid_coverage`, `qa_status` and `provenance_id`.
