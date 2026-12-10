# Technical methods and limitations

The planned target is `100 × sand valid area / total valid observed area` for each approximately 1 km road segment and its 200 m each-side buffer. Unknown and invalid pixels are excluded from the target denominator but retained in valid-coverage reporting. Low coverage becomes missing under a threshold frozen from development evidence.

Forecast rows join outcomes to the exact next calendar quarter. The primary design trains on 2021–2023 target quarters from non-held-out corridors, selects settings on their 2024 targets, and tests 2025 targets on the excluded corridor. Preprocessing and learned target construction must remain inside training where applicable. Model comparison uses matched eligible rows.

This repository currently has no approved corridor data, satellite archive, ERA5-Land responses, or human annotations. Accordingly, no mapping quality, coverage, forecast metric, scientific conclusion or operational latency claim is reported. Product latency is unverified, so a future run is retrospective unless publication timing is demonstrated. Mapped surrounding sand exposure is not direct evidence of pavement obstruction or safety impact.

