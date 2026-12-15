# Independent sand-reference annotation protocol

The candidate CSV is an unlabeled sampling frame, not ground truth. Annotators must inspect independent, dated imagery and must not open mapper prediction layers before recording a label. Use `sand` only when exposed mobile or dune sand occupies the annotated footprint; use `non-sand` for asphalt, vegetation, buildings, rock, bare non-sandy soil, or salt-flat/sabkha surfaces; use `uncertain` for mixed pixels, unclear imagery, or unresolved registration. Do not force a binary decision.

Accept imagery only when the acquisition date and source are recorded, the full cell footprint is visible, and two-axis registration can be checked with stable landmarks. Prefer reference dates near the target quarter and record the temporal offset. Annotators should record confidence (`high`, `medium`, `low`), annotator, reviewer, and reasons for uncertainty. A second reviewer independently labels at least 20% of accepted sites; disagreements are adjudicated without consulting mapper outputs. Diagnostic saturated sites and representative accuracy-assessment sites must remain separate.

Validate a completed file with:

```bash
.venv/bin/python scripts/validate_annotation_packet.py path/to/completed.csv --out outputs/review/annotation_validation.json
```
