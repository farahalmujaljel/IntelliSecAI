# IntelliSecAI 2027 two-corridor readiness

Verified locally on 12 December 2026. Counts come from the archived geometry,
Sentinel-2 catalogue manifests, SCL-masked composite checkpoints, reference
tables and ERA5-Land coverage exports. Catalogue availability is not treated as
processed imagery, and exploratory targets are not treated as paper targets.

## Scope

| Corridor ID | Corridor | Length (km) | Study segments | Segments with approved targets | Evaluated segments |
|---|---|---:|---:|---:|---:|
| `ahsa_salwa` | Al-Ahsa–Salwa | 152.7227 | 153 | 0 | 0 |
| `batha_haradh` | Al-Batha–Haradh | 260.6728 | 261 | 0 | 0 |
| **Total** | | **413.3955** | **414** | **0** | **0** |

Segmentation uses 1,000 m chainage intervals, retains each short terminal
remainder and creates flat-ended 200 m buffers on each side in EPSG:32639. The
full source package still contains 789 segments across four MHEEL corridors.

## Coverage audit

| Input | Al-Ahsa–Salwa | Al-Batha–Haradh |
|---|---|---|
| Sentinel-2 catalogue | 20/20 quarters; 1,570 acquisitions; 52–109 per quarter; all 153 segments intersect catalogue scenes | 20/20 quarters; 1,645 acquisitions; 55–110 per quarter; all 261 segments intersect catalogue scenes |
| Fully processed, SCL-masked segment-quarters | s0001 in 2021Q1 only; 29/29 catalogue scenes validated. Q2 has one additional validated scene checkpoint but no accepted composite. | 0 |
| ERA5-Land | 3,040/3,060 segment-quarters. CDS returned all five variables as non-finite at 24.8°N, 50.8°E, so s0151 is explicitly rejected in all 20 quarters. | 5,220/5,220 segment-quarters |
| Dated confirmed development labels | s0050, Sentinel-2 2021-11-15 / reference 2021-11-17: 7 sand, 2 non-sand | s0154, Sentinel-2 2024-09-25 / reference 2024-09-24: 5 sand, 4 non-sand |
| Independent two-class assessment labels | 0 | 0; s0150 was previously reviewed and is diagnostic only |

The archived products use Sentinel-2 SCL at native 20 m for validity masking;
red and NIR are native 10 m and SWIR bands are native 20 m. Catalogue manifests
cover scene metadata only. A segment-quarter is not usable until all selected
pixels/scenes, masks, coverage and provenance pass the quarterly rule.

The smallest theoretical chronological sequence is three consecutive quarters:
lag, issue and exact-next-quarter target. No active segment currently has such a
sequence. Eligible forecast rows are therefore zero in every target period from
2021Q2 through 2025Q4; training, validation and test each contain zero rows.

## Mapping development check

The fixed 18-row table contains 12 sand and 6 non-sand labels. Standardization
for the L2-regularized logistic model is fitted on each nine-row training site.
When trained on Salwa s0050 and checked on Batha–Haradh s0154, correct counts are
5/9 for both rules and 9/9 for logistic regression. In the reverse direction,
they are 7/9, 8/9 and 7/9. These tiny cross-site results are exploratory, not
independent mapping accuracy.

## Gate and artifact policy

Before forecasting, obtain a previously unused active-corridor site with dated,
registered labels from both classes; freeze the mapping and valid-coverage
rules; and process enough consecutive segment-quarters for the planned
2021–2023/2024/2025 chronological split. The reserved Riyadh site remains
outside this paper. Until the gate passes, no real model, predictions or metrics
exist under `outputs/models/` or `outputs/results/`.

Local evidence paths (ignored research artifacts) are:

- `outputs/qa/paper_study_geometry_verification.json`
- `outputs/qa/paper_study_area.pdf`
- `outputs/satellite/archive_inventory/`
- `outputs/satellite/bounded_archive_review/ahsa_salwa-s0001/2021Q1/`
- `outputs/weather/archive_quarter_coverage.csv`
- `outputs/review/sand_mapping_cross_corridor_followup/`
- `outputs/paper_2027/segment_quarter_audit.csv`
- `outputs/paper_2027/resume_status.json`

The tested immediate resume command is:

```bash
.venv/bin/mheel --config configs/paper_2027.json satellite-archive-batch ahsa_salwa 2021Q2 --stage-mib 400 --segments 1 --scenes 2
```

