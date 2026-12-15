# Human review of the registered reference cells

This package asks people to label 608 Sentinel-2 10 m cells at six registered sites:
- Batha–Haradh: s0030, s0065 and s0236
- Al-Ahsa–Salwa: s0039, s0129 and s0143

It follows `docs/annotation_protocol.md`. It is blinded:
- The cells are shuffled and carry neutral ids (`RV-0001`…).
- The package doesn't show the technical annotator's labels or any mapper output.
- It doesn't say which cells were used in the earlier technical scoring.

The id-to-cell key is in `../sealed/key.csv`. Do not open it.

## What each reviewer does

1. Open `review.html` in Chrome or Safari from this folder, and enter your name.
2. For each cell, judge the **dated reference image** on the left of the chip.
   - The yellow square is the 10 m cell at its registered position.
   - The cyan box is the shift envelope: the positions the cell could occupy given the registration uncertainty.
   - The right half shows the Sentinel-2 scene of nearly the same date, for context only.
3. Choose one label:
   - **sand**: exposed loose or aeolian sand fills the whole cyan box.
   - **non-sand**: one non-sand surface fills the whole cyan box. This includes gravel, rock, a sabkha or salt flat, bare compact soil, asphalt, buildings and vegetation.
   - **uncertain**: there are mixed surfaces or an edge inside the box, or you can't identify the surface.
   - **unusable**: the reference image can't support a judgement, for example cloud, blur, a seam, or a footprint that isn't visible. Write the reason.
4. For sand or non-sand, record your confidence (high, medium or low) and the surface type.
5. Click **Export CSV** and send the file to the coordinator. You can resume later with **Resume from CSV**.

The page also works in any spreadsheet: fill `review_sheet.csv` using the same columns, one copy per person. The cell table `cells.csv` and `cells.geojson` give each cell's footprint for QGIS. The geojson polygons are the unshifted Sentinel-2 cells in WGS84; `cells.csv` also gives the footprint in EPSG:32639.

## Independence and adjudication

- At least two people label independently, without seeing each other's sheets.
- `scripts/check_human_review.py agree` reports raw agreement, Cohen's kappa and per-site agreement. It writes an adjudication sheet that lists every disagreement.
- A third person, who is not one of the two annotators, sets `adjudicated_label` for each disagreement without consulting any mapper output.
- `finalize` writes the final human labels with a checksum.
- Only after that, `unseal` joins them to the technical labels to show how far the human review confirms them.
- Approving the final labels for use in the paper is a separate project decision.

## Imagery and lawful access

The dated reference images are Esri World Imagery, used under the Esri Master License Agreement. The image chips are crops exported from that service. They stay on the device that made them and are not sent to reviewers. Each site's `reference.json` records the tile range and `tiles_sha256`, so a rebuilt copy can be confirmed identical.

**Before anyone starts labelling, the methods lead confirms in writing that:**
- each reviewer may view World Imagery under the project's or their own Esri terms, for example through a free ArcGIS account
- reviewers will view the imagery online and not save, screenshot or export it

**Why viewing online is valid here.** On 16 December 2026, `scripts/check_reference_currency.py` re-fetched the live tiles at all six sites. They are byte-for-byte identical to the tiles registered on 14 December, and the live capture dates match the recorded ones:

| Site | Capture date |
|---|---|
| Salwa s0039 | 2021-11-17 |
| Salwa s0129 | 2024-10-09 |
| Salwa s0143 | 2025-04-06 |
| Batha s0030 | 2023-03-07 |
| Batha s0065 | 2025-04-10 |
| Batha s0236 | 2024-05-04 |

Esri updates World Imagery over time, so the coordinator reruns that check on the day labelling starts and again when it ends. If a site has changed, its cells are labelled `unusable` with the reason "reference imagery changed". No one may substitute a different date.

**Step by step, for each reviewer:**
1. Unzip `human_review_reviewer_bundle_2026-12-16.zip`. Open `review.html` in Chrome or Safari and enter your name.
2. In a second window, open ArcGIS Map Viewer (https://www.arcgis.com/apps/mapviewer/index.html) and sign in. Set the basemap to **Imagery**.
3. Choose **Add layer → Add layer from file** and load `cells_registered.geojson` from the bundle. Style it by the field `kind`:
   - `envelope`: cyan outline, no fill
   - `registered_cell`: yellow outline, no fill
4. For the cell shown in `review.html`, go to its registered centre (shown on the page, also `registered_latitude`/`registered_longitude` in `cells.csv`). Zoom until the 10 m cell fills a good part of the screen; the imagery is about 1.1 m per pixel, so zoom level 18 to 19.
5. Click the imagery and check the capture date, using the Imagery basemap's citation or metadata. If it doesn't match the cell's `reference_date`, label the cell `unusable` with the reason "date mismatch".
6. Judge only what is inside the **cyan envelope**:
   - **sand**: loose or wind-blown sand fills the whole envelope, with no pavement, gravel, rock, vegetation or buildings inside it.
   - **non-sand**: one non-sand surface fills the whole envelope.
   - **uncertain**: the envelope holds mixed surfaces or an edge, or the surface can't be told apart, for example bright compact soil against pale sand.
   - **unusable**: cloud, haze, blur, a mosaic seam or a date mismatch, or the cell can't be found. Write the reason.

   When in doubt, choose uncertain. A wrong confident label costs more than an uncertain one.
7. For sand and non-sand, set confidence and surface type. Add a note for anything unusual.
8. Don't look at the Sentinel-2 cell maps, technical labels, mapper outputs or another reviewer's sheet before you finish. Don't discuss individual cells with the other reviewer.
9. When you finish, or stop for the day, click **Export CSV**. Send the file only to the coordinator, named `review_sheet_<your initials>.csv`. **Resume from CSV** continues later.

**What the coordinator does:**
- checks each returned sheet with `scripts/check_human_review.py validate <sheet> --complete`
- runs `agree` on the two sheets
- gives the adjudication sheet to the third person, who also views the imagery online and does not see mapper output
- runs `finalize`, then `unseal`

`sealed/key.csv`, the six sites' `blind_labels.csv` files and every mapper prediction stay with the coordinator until `finalize` has run.
