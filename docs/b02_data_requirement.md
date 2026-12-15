# Spectral data the red-blue candidate needs (B02 and optional AOT)

Written 16 December 2026 for coordination between the two devices. The red-blue candidate is defined in `outputs/review/illumination_candidates/candidates_v0.json` (SHA-256 `41b24974…891d`) as:

- (red − blue)/(red + blue) ≥ 0.2833
- with NDVI ≤ 0.2 and SWIR1 ≥ 0.08

The archive keeps B04, B08, B11 and SCL, so the candidate is missing exactly one band: **B02**.

## Exact specification

| Item | Requirement |
|---|---|
| Band | Sentinel-2 L2A **B02** (blue), native 10 m |
| Products | the **same products** (`scene_id`) whose B04/B08/B11 windows feed each segment-quarter composite. Never a different product or processing baseline for the same acquisition. |
| Grid | the per-segment grid of `mheel.cog_archive.segment_grid` (EPSG:32639, 10 m, buffer bounds snapped to 10 m), nearest-neighbour, the same as B04 |
| Values | lossless DN, uint16, nodata 0 |
| Scaling | reflectance = (DN + BOA_ADD_OFFSET) / 10000, with the offset read per product (−1000 from baseline 04.00, as for B04). Public COGs: scale 0.0001 and offset −0.1, applied only when the item says the offset is not yet applied. |
| Mask | none new. Reuse the product's SCL window and the existing valid-class set. |
| Storage | a **separate** file per product, for example `<scene_id>.b02.npz` with keys `<segment>__b02`. Existing verified windows, ledgers and checksums stay untouched. |
| Provenance | asset href or OData node, checksum, scaling and baseline per product, recorded as for B04 |

**Optional, diagnostic only:**
- **AOT**: aerosol optical thickness, L2A, 20 m, scale 0.001 and no offset. It would test whether the red-blue index's residual seasonal swing (less sand in Q2–Q3) follows summer aerosol. Store it in the same separate file as `<segment>__aot`.
- **B03 (green)**: green–blue also separates the development classes. It is only needed if a two-index rule is developed.

## How much, in three stages

1. **Development, now. Batool's device, no 2025.**
   - The fixed 30-segment Salwa subset for 2022–2024, then an equivalent Batha subset for 2021–2024.
   - The same systematic rule (every fifth segment) excludes the evaluation sites (s0030, s0065, s0236) and the Batha development segment s0154.
   - It needs only Farah's finished B04/B08/B11 windows and run records for those quarters. Reading B02 is done here, with `scripts/development_blue_windows.py`.
2. **Independent evaluation.**
   - Fresh sites need B02 only for the one Sentinel-2 scene matched to each reference image.
   - The site registration already reads it (`sites/*/sentinel.npz` holds blue), so nothing extra is needed.
3. **Production target**, only if the red-blue candidate is chosen after fresh evaluation:
   - B02 for all 414 segments × 20 quarters, from the same products as the composites.
   - That is Farah's device's job, ideally in the same pass as the other bands, so each product is opened once.

## Size and time, measured on Salwa 2021

These are measurements on Salwa 2021, plus extrapolations from them.

**Measured:**
- Salwa 2021 has 323 validated products and 17,229 segment-scene windows, about 28 per segment-quarter.
- The existing B04/B08/B11/SCL windows use 432 MB.
- The B02 read for the 30-segment subset (323 products) used 38 MB. A separate one-band pass took roughly an hour, with transient truncated responses retried.

**Extrapolated:**
- **Production B02:** at about one third of the existing DN storage, roughly 1.5–2 GB for both corridors over 2021–2025. The existing windows would be about 5.8 GB, scaling by segments and years.
- **Time:** reading B02 in the same pass as the other bands adds about one band open per product. A separate pass costs about as long as a new archive pass, so avoid it.

## What is not needed

- No new scenes, composites or quarters.
- No change to the frozen brightness-gap mapper or to the original rule.
- No 2025 reads for development or mapper selection.
