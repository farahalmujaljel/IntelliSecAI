# Technical evidence index

| Evidence | Artifact and command | Units and denominator |
|---|---|---|
| Approved geometry and study map | `outputs/qa/study_geometry_verification.json`, `study_area.svg` and `study_area.pdf`. Run `scripts/verify_study_geometry.py` with the project Python. | Four source KMZs, 789 buffers, UTM zone 39N metres. |
| Validated weather coverage | `outputs/weather/snapshot/archive_quarter_coverage.csv` and `archive_report.json`. Run `mheel weather-archive --snapshot`. | Available segments out of approved segments by corridor-quarter. Archive target is 15,780 rows. |
| Imagery catalogue coverage | `outputs/satellite/archive_inventory/`. Run `mheel satellite-archive-inventory`. | Unique footprint-intersecting scenes and segments by corridor-quarter after the configured catalogue cloud filter. Raster validity is assessed separately. |
| Archive raster batches | `outputs/satellite/archive_review/`. Run `mheel satellite-archive-batch CORRIDOR YYYYQn --segments N`. An optional `--scenes N` bounds a partial trial. | Scene count against each segment's catalogue denominator. Completed segment-quarter outputs are reused. |
| Native imagery and pilot composites | `outputs/satellite/reference_review/scene_audit.json`, GeoTIFFs, PNGs and `coverage.csv`. Run `mheel satellite-review` after the current writer exits. | BOA reflectance and valid 10 m grid-cell counts inside the 200 m buffer. |
| Pilot reference anchors | `outputs/satellite/reference_review/pilot_review_samples.csv`. Run `scripts/build_pilot_reference_packet.py` with the project Python. | Pixel centres sampled from the published composites. Each sample includes the composite hash, location and quarter. One segment group for development internal review. |
| Exploratory pilot persistence | `outputs/exploratory/abqaiq_persistence_2024/`. Run `mheel pilot-forecast` after both quarter inputs are published. The optional `mheel satellite-review --quick-q2` uses the designated Q2 reference scene in a separate directory. | Provisional mapped fraction in percent of valid buffer area. Differences are percentage points. The single-scene pair has limited temporal coverage. |
| Real forecast outputs | `outputs/research/`, pending approved target evidence and a validated panel. Run `mheel build-panel` then `mheel research-experiment`. | Predictions and errors in percentage points. The frozen manifest records panel and split hashes and selected settings. |
| Fixture model and prediction replay | `outputs/synthetic/results/`. Run `mheel synthetic-experiment`, then `scripts/verify_saved_experiment.py` with the result directory, fixture panel and fixture split CSV. | Serialized pipelines have per-file hashes. Replay compares fitted model predictions to the CSV within 0.000001 percentage points. |
| Weather exposure in matched cohorts | `outputs/weather/matched_cohort_weather_exposure.json` and `missing_segment_quarters.csv`. Run `scripts/audit_weather_cohort.py`. | Potential exclusions by fold and role, before approved target and lag eligibility. |

Use `mheel pilot-forecast --full-only` to publish the recalculated comparison under `outputs/exploratory/abqaiq_persistence_2024_full_composites/` only after both catalogue denominators pass. Run `scripts/build_pilot_reference_packet.py --archive` to refresh the aggregate internal-review packet from published archive composites.

## Disk-bounded archive resume

Run `.venv/bin/python scripts/plan_bounded_archive.py` to refresh the 80-row schedule. The schedule interleaves consecutive quarters across the train, validation and test eras and all corridors. Run a scheduled `satellite-archive-batch` command with `--stage-mib 400` to reuse the permanent cache and cap native staging. Add `--scenes N` for a partial checkpoint or `--checkpoint-only` to stop after committing a new crop. Resume with the same or larger scene limit. Replays verify the saved crop hash and grid settings and can run from crops alone. The workflow retains lossless reflectance, SCL and valid masks, verifies them on reopen, and then removes only the new workflow's staged native files.

The two-scene cached batch for `abqaiq_salasil-s0001/2024Q1` replayed twice with GeoTIFF SHA-256 `d4f7b529f867243f62abf8a4ad093d2833b4669a738694427af274f57dc7c9c4`. The source products total 433,427,798 bytes across two scenes read sequentially. The largest source set measured 271,183,043 bytes. Its replay staged zero native bytes. The published coverage remains partial at 2 of 23 catalogue scenes.

Run `mheel build-targets --exploratory` followed by `mheel exploratory-experiment` after new composites publish. The exploratory training gate requires complete lag, issue and exact-next-quarter composites, nonempty valid buffer coverage and matched weather. A fold requires at least 12 training, four validation and four held-out rows. The approved research gate is separate.

The bounded queue runs with `.venv/bin/python scripts/run_bounded_schedule.py --verify-scene CHECKPOINT_JSON` after an uncached proof and offline replay. It carries each corridor's lag → issue → target sequence before the fourth-quarter extension, retries an unfinished segment-quarter once and retains completed crop checkpoints. The first pass focuses on one segment per corridor-quarter. `outputs/satellite/bounded_archive_queue.json` records queue state. After a complete result, the runner refreshes targets and split diagnostics, attempts the exploratory training gate, and replays any trained models.

The uncached Abqaiq–Salasil 2025Q1 proof staged 270,013,440 bytes in 860 seconds, approximately 0.30 MiB/s with decode and validation included. It retained a 42,494-byte lossless crop plus a 7,181-byte checkpoint. The offline raster matched the reopened crop, and only the staged assets for that scene were reclaimed. See `outputs/satellite/bounded_archive_review/abqaiq_salasil-s0001/2025Q1/staging_measurement.json`. The archive queue started with Al-Ahsa–Salwa 2021Q1 as the first lag quarter.

Archive segment ordering prefers the largest count of validated weather quarters with every modeled weather feature, with stable segment ID as a tie-breaker. This orders work without changing archive scope or the catalogue filter. The first queued Al-Ahsa–Salwa segment is `ahsa_salwa-s0001`, which has all 20 weather quarters. Run `.venv/bin/python scripts/audit_archive_first_pass.py --start-epoch 1796979865` to refresh observed output rates and the catalogue/weather ceiling. One fixed segment per corridor can supply at most 30 train, 12 validation and four test rows per fold under the current dates. This ceiling assumes complete usable composites and the four held-out rows are repeated observations of one segment.

Use `--share-scenes` with bounded staging and at least two segments for native product fan-out within one corridor-quarter. One existing cached Abqaiq–Salasil product produced two verified aligned crops without new downloads. Staged inputs are kept through all requested crop checkpoints before reclamation. The regression fixture checks shared-stage retention and verifies that existing cache files are preserved.

The cached-product crop benchmark in `outputs/satellite/cached_window_benchmark.json` compared seven alternating warm-cache runs of explicit Rasterio source windows against production WarpedVRT. B04, B08, B11, SCL and valid masks matched exactly on the 10 m buffer grid. Median times were 0.129 s for the explicit window and 0.126 s for the existing route. Both used zero network bytes. Source-window bytes measure decoded arrays and do not measure physical JP2 reads. Keep the existing shared-product native staging route.

After the full Salwa 2021Q1 batch publishes, `.venv/bin/python scripts/estimate_salwa_remaining.py --q1-start-epoch 1796979866` measures elapsed batch time and estimates remaining Q2 and Q3 scenes at the observed Q1 rate. Run `.venv/bin/python scripts/verify_salwa_sequence.py` after all three publish and the exploratory targets are refreshed.

## Human target handoff

Use the [annotation guide](annotation_guide.md). Return a reviewed CSV with sample ID, group, split, dated reference source, evidence type, label, confidence and annotator. Stage it with `.venv/bin/python scripts/import_reference_labels.py REVIEWED.csv outputs/qa/reference_development`. Reserve independent groups for assessment.

The approval JSON must contain `version`, `rule_parameters` (the agreed `ndvi_max`, `brightness_min` and `swir_min`), `minimum_valid_coverage`, `reviewed_labels_artifact` (repository-relative path), and `reviewed_labels_sha256`. Set the same version, parameters and coverage in `configs/project.json` and set `target.approval_artifact` to the approval JSON. Generate and replay the approved workflow:

```bash
.venv/bin/mheel build-targets
.venv/bin/mheel build-panel
.venv/bin/mheel research-experiment
.venv/bin/python scripts/verify_saved_experiment.py outputs/research data/processed/panel.csv outputs/research/loco_manifest.csv
```

`.venv/bin/mheel build-targets --exploratory` publishes provisional real targets, a joined panel and matched split counts in `outputs/exploratory/real_targets/`. It leaves the approved target path intact. The full research run requires usable real imagery and matched cohorts for all four held-out splits.
