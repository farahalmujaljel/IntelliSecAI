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

## Imagery

The chips are crops of Esri World Imagery, licensed under the Esri Master License Agreement. They stay on the device that made them and are not redistributed. Another device rebuilds them by re-running the site registration and this package script. Each site's `reference.json` records the tile range and `tiles_sha256`, so the rebuilt imagery can be confirmed identical.
