# Reviewer access confirmation: human review of the 608 blinded cells

The coordinator fills in this form, and the methods lead signs it, **before any reviewer opens the reference imagery**. Keep the signed copy with the review results. The procedure itself is in `docs/human_review_protocol.md`, under "Imagery and lawful access".

## A. Imagery and terms

The reference images are Esri World Imagery captures, viewed online. They are not saved, screenshotted or exported:

| Site | Capture date |
|---|---|
| Salwa s0039 | 2021-11-17 |
| Salwa s0129 | 2024-10-09 |
| Salwa s0143 | 2025-04-06 |
| Batha s0030 | 2023-03-07 |
| Batha s0065 | 2025-04-10 |
| Batha s0236 | 2024-05-04 |

- [ ] The methods lead has read the terms that apply to World Imagery for this project (Esri Master License Agreement, or the terms of each reviewer's ArcGIS account) and confirms that online viewing for research annotation is permitted.
- [ ] Each reviewer views the imagery in an Esri viewer (ArcGIS Map Viewer, basemap **Imagery**) under their own account or the project's account.
- [ ] No reviewer saves, screenshots, exports or redistributes the imagery. Only the labels and notes leave the viewer.
- [ ] On the first day of labelling, the coordinator ran `scripts/check_reference_currency.py`, and all six sites reported `unchanged`. Run date: ______________
- [ ] On the last day of labelling, the coordinator ran it again. Run date: ______________. If a site changed in between, its cells are labelled `unusable` with the reason "reference imagery changed".

## B. People and independence

| Role | Name | ArcGIS account confirmed | Has not seen technical labels or mapper outputs |
|---|---|---|---|
| Reviewer A | | ☐ | ☐ |
| Reviewer B | | ☐ | ☐ |
| Adjudicator (not A or B) | | ☐ | ☐ |
| Coordinator (holds the sealed key) | | n/a | n/a |

- [ ] Reviewers receive only `human_review_reviewer_bundle_2026-12-16.zip`, SHA-256 `c621a27038a29cece3fa2454d50b04c1ec4775d508ed89a8a670f301bf886aa4`.
- [ ] The full transfer package, which contains `sealed/key.csv`, the six `blind_labels.csv` files and the mapper predictions, stays with the coordinator.
- [ ] Reviewers A and B label independently and don't discuss individual cells.
- [ ] Salwa s0010 B03P01 is not part of this review. It is handled separately once its packet arrives.

## C. Pilot

- [ ] Each reviewer first labels the same 20 cells (RV-0001 to RV-0020) and records the time taken, then continues. The pilot cells stay in the sheet, and their time per cell plans the representative sample.
  - Minutes for 20 cells, reviewer A: ______
  - Minutes for 20 cells, reviewer B: ______

## Sign-off

Methods lead: ______________________ Date: ____________

Coordinator: ______________________ Date: ____________

The labels are not approved by this form. Approving the final human labels for the paper is a separate decision, made after `finalize`.
