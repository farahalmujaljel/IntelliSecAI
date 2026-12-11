# Study execution checklist

1. **Checkpoint.** Inspect active command sessions and on-disk manifests before resuming. Read the implementation plan and runbook. No standalone revised Codex prompt was located in the repository. The pasted handoff supplies the current requirements.
2. **Geometry.** Run `MPLCONFIGDIR=/tmp/mheel-mpl .venv/bin/python scripts/verify_study_geometry.py`. It checks local approved KMZ hashes and Drive IDs against provenance, then audits source layers, IDs, chainage, measured lengths and 200 m buffers. See `outputs/qa/study_geometry_verification.json` and the editable study-area map.
3. **Weather.** Run `mheel weather-archive --snapshot` for a read-only acquisition checkpoint in `outputs/weather/snapshot/`. After the live run exits, inspect its report and resume missing batches with `mheel weather-archive --limit 10`. Acceptance is 20 complete quarters per corridor and 15,780 unique segment-quarter rows. The 94-row pilot is retained. Quarterly directional summaries and a final units audit remain open.
4. **Imagery.** OData access and one full scene passed. Monitor the 53-scene pilot, verify both quarter exports, prepare buffer overlays and record scene counts and observed area. Scale catalogue inventory and acquisition after pilot QA. Landsat remains outside the primary design.
5. **Target.** Use the existing annotation guide and review packet. Alaa supplies development evidence and Lina holds assessment groups apart through rule freeze. Obtain genuine labels, record their source and date, freeze the coverage threshold and quantify mapping errors before marking targets eligible.
6. **Panel.** Join by corridor, segment and exact issue quarter. Attach Q1 weather to the Q1 issue. A Q2 target and single-segment persistence error require both quarters to pass mapping QA. Build the corridor-quarter feasibility report from eligible rows and obtain supervisor approval for any scope change.
7. **Evaluation.** Freeze the panel, cohort, preprocessing and model settings before reading held-out scores. Run all four folds, matched weather ablation, error analysis and independent rerun. Current results artifacts are fixture evidence only.
8. **Paper and archive.** Fill the manuscript from verified artifacts. Add coverage, performance, ablation and error figures after the relevant gates pass. Confirm submission rules, authorship and supervisor approval. Store frozen artifacts and reproducibility evidence according to the archive manifest.

## Validated checkpoint, 11 December 2026

The geometry audit passed for 789 segments and buffers. The weather snapshot validated 73 batches and 11,874 segment-quarter rows. It lists 32 missing batches by cell and date. Abqaiq–Salasil has 2 complete and 18 missing quarters. Al-Ahsa–Riyadh and Al-Ahsa–Salwa each have 20 partial quarters. Al-Batha–Haradh has 20 complete quarters. The weather acquisition remains active. Rebuild archive features locally after it exits to apply the current directional feature schema.

Two native Sentinel-2 scenes have passed the running audit. The published Q1 review image was produced from the earlier first-scene validation and is provisional. The full Q1–Q2 composite run remains active. Reference annotations, rule freeze, the real persistence pair and scored held-out folds remain pending.

## Submission rules

The [conference CFP PDF](https://www.intellisecai.org/cfp.pdf) states six IEEE A4 pages, 31 December 2026 and single-blind review. The [EasyChair CFP](https://easychair.org/cfp/IntelliSecAI2027) lists eight pages and 15 January 2027. Keep the six-page and earlier-date planning assumptions until Farah confirms the applicable portal rules and cutoff. The team PDF approval target remains 29 December.
