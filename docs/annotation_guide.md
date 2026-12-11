# Sand reference annotation guide

Each packet must include a stable sample ID, corridor/segment, grouped location or scene ID, reference source, acquisition time, resolution/spatial accuracy when known, annotator, split (`development` or `assessment`), label, confidence and notes.

Labels are `sand`, `bright_bare_soil`, `vegetation`, `built_surface`, `other_non_sand`, and `uncertain`. Annotators must use `uncertain` when resolution, temporal mismatch, shadow, cloud, mixed pixels or boundary ambiguity prevents a defensible label. Uncertain evidence is not forced into a binary class.

Nearby or near-duplicate evidence belongs to one group and one split. Development labels are available to rule calibration; assessment labels remain with Lina until the mapping rule and minimum coverage threshold are frozen. Disagreements receive two original labels and an adjudicated label with adjudicator, date and rationale. Source satellite inspection without independent evidence is marked `internal_qa`, not independent validation.

Add an `evidence_type` column using `independent` for an independently sourced reference and `internal_qa` for interpretation of the source imagery. Alaa can stage completed development labels with `.venv/bin/python scripts/import_reference_labels.py REVIEWED.csv outputs/qa/reference_development`. Lina can use a separate assessment directory after rule freeze. Import records evidence and checks group consistency. Target freeze and adjudication are separate decisions.

