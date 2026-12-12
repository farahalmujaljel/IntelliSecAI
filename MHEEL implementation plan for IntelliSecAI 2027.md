# MHEEL implementation plan for IntelliSecAI 2027

**Paper:** Quarter-Ahead Forecasting of Sand Cover Along Saudi Road Corridors Using Satellite and Weather Data  
**Team:** Farah Almujaljel, Alaa Bughararah, Aryam Baragash, Raneem Bahobail, Batool Ashour and Lina Alqahtani  
**Supervisors:** Dr. Jumanah Alshehri and Dr. Wadha Almattar  
**Conference topic:** Smart Cities and Sustainable Development → Smart transportation systems and mobility solutions. Computational Intelligence → Machine learning aشpplications is a secondary fit if the submission form allows multiple topics. [Conference CFP][cfp]

## 1. Conference deadlines and team milestones

| Milestone | Conference date | Team target |
|---|---|---|
| Initial full paper | **31 December 2026** in the conference CFP | **29 December** PDF approval and upload target. **30 December** confirmation buffer |
| Acceptance notification | **31 January 2027** | **2 February** assign reviewer comments if accepted |
| Final paper | **28 February 2027** | **21 February** revised draft. **25 February** camera-ready upload |
| Conference | **24–25 March 2027**, PMU, Al Khobar, hybrid | **14 March** slides ready. **20 March** full rehearsal |

The conference PDF gives a six-page A4 limit and a 31 December deadline. The public EasyChair CFP lists an eight-page limit and 15 January 2027 for abstract registration and full submission. Use **six IEEE A4 pages, including references as a planning assumption, and the earlier deadline**. Farah checks the live submission portal and obtains written confirmation of the applicable deadline, cutoff time and page limit from the organizers. The PDF describes single-blind review and expects specific results. [Conference website][site] · [Official PDF][cfp] · [EasyChair CFP][ec] · [Submission portal][portal] · [IEEE template][ieee]

## 2. Research scope and experiments

The IntelliSecAI 2027 paper and current implementation use **Al-Ahsa–Salwa and Al-Batha–Haradh only**. Their verified IDs are `ahsa_salwa` and `batha_haradh`. Al-Ahsa–Riyadh and Abqaiq–Salasil remain in the broader MHEEL graduation project for later implementation. Preserve the proposal's approximately **1 km segments**, **200 m buffer on each side** and **2021–2025** archive. The paper scope is 153 Salwa segments (152.7227 km) plus 261 Batha–Haradh segments (260.6728 km), or 414 segments and 413.3955 km total. Predict the **percentage of valid observed area mapped as sand in each segment buffer in the next calendar quarter**. Interpret this as surrounding corridor exposure. Evidence of pavement accumulation requires dated, road-level observations. [MHEEL final report, abstract and §§3.1.7–3.1.8][report] · [MHEEL final presentation][slides] · [Sentinel-2 mission][s2]

| Question | Experiment | Required output |
|---|---|---|
| How accurately can next-quarter sand cover be forecast chronologically across the two study corridors? | Compare persistence and the approved regularized regression model on common test rows. Include seasonal naïve only on the matched subset with a valid previous-year observation. | Pooled and per-corridor MAE in percentage points, RMSE, R² where defined, actual dates, evaluated segments and counts |
| Does using past weather improve forecasting? | Compare XGBoost using sand history and season against the same model family using those inputs plus ERA5-Land weather. Match evaluation rows and tuning rules. | Difference in MAE overall and by corridor |
| Where are forecast errors greatest? | Inspect signed errors and absolute errors by corridor, quarter and magnitude of observed change. Compare high-error cases with observation quality and mapping evidence. | One error figure and a short discussion of failure cases |

**Verified readiness on 12 December 2026.** The Sentinel-2 catalogue covers all
414 study segments in all 20 quarters, but only Salwa s0001 in 2021Q1 has a
complete active-corridor pixel composite. ERA5-Land covers 8,260 of 8,280 study
segment-quarters; the 20 missing rows are Salwa s0151. The mapping development
table contains 18 confirmed labels (12 sand and 6 non-sand) across Salwa s0050
and Batha–Haradh s0154. Batha–Haradh s0150 is diagnostic and cannot be reused as
an untouched test. No new active-corridor site has independently verified
two-class labels. Therefore approved target segments, evaluated segments, and
eligible forecast rows are zero in every period. Do not train or report a real
forecasting model until those gates and consecutive quarterly composites exist.

**Proposed paper scope for supervisor confirmation.** Use Sentinel-2 L2A as the primary imagery source and ERA5-Land as the weather source. Use Landsat only as a separately documented sensitivity analysis if coverage and comparability support it. Focus the manuscript on continuous forecasting. The broader project also includes risk thresholds, dashboard development and SandLab. If the supervisors require the proposal's AHP comparator, compare it on a ranking endpoint or first calibrate its output to sand-cover percentages using development data. [MHEEL final report][report] · [MHEEL final presentation][slides] · [Copernicus ERA5-Land][era] · [Forecasting benchmarks and time-series validation][fpp]

## 3. Six-person work distribution

Hours are proposed **focused effort** across December, including implementation, review, writing and coordination. They assume the pilot can use imagery and weather already accessible to the team. Re-estimate on 16 December using actual processing and QA effort.

| Owner | Technical responsibility and deliverable | Writing or coordination responsibility | Technical / writing and coordination |
|---|---|---|---|
| **Farah** | Own geometry and imagery preprocessing. Produce stable segment IDs, buffers, scene inventory, masking and reproducible quarterly composites. Hand composites and provenance to Aryam. | Write study area and source data. Integrate manuscript, coordinate supervisors and submit. | **17–19 h / 7–9 h** |
| **Alaa** | Own reference evidence collection and annotation protocol. Locate dated imagery, label development samples, independently label a subset of Lina's validation samples and audit the closest prior work. | Write introduction, related work and reference-data protocol. Verify citations. | **17–19 h / 7–9 h** |
| **Aryam** | Own sand classification and target construction. Develop one mapping workflow, tune with development evidence, freeze the rule and export quarterly sand fractions, valid coverage and flags. | Write sand-mapping and target methods. Review reference disagreements with Alaa and Lina. | **19–21 h / 5–7 h** |
| **Raneem** | Own weather processing, joins, split manifests and reproducibility. Build the modeling panel, audit timestamps and rerun the frozen experiment independently. | Write feature engineering, fold construction and reproducibility. | **19–21 h / 5–7 h** |
| **Batool** | Own baseline and model implementation, tuning, test scoring and weather ablation. Deliver fold-level predictions and metrics with versioned settings. | Write forecasting methods and quantitative results. Verify reported values with Lina. | **19–21 h / 5–7 h** |
| **Lina** | Own independent sand-map assessment and forecast error analysis. Hold out reference samples from mapping calibration, assess the frozen maps, investigate bright-soil confusion, and analyze the held-out forecast errors. | Write mapping-quality results and failure cases. Produce the study-area and results figures. | **19–21 h / 5–7 h** |

**Allocate image batches by effort.** Farah, Alaa, Aryam and Lina each take a bounded processing or scene-QA batch once the shared workflow passes the pilot. Split heavy corridors by part. Use the pilot's time per scene and expected manual reviews to size each batch. Reserve Farah's time for the imagery pipeline and submission, Aryam's for mapping calibration, and Lina's for independent validation and post-test analysis before distributing extra scenes. Raneem and Batool carry the integrated dataset and experiment critical path. On 16 and 22 December, compare each member's remaining hours and transfer a named batch or review task if one owner is overloaded. Keep target-validation samples under Lina's control until calibration is frozen.

## 4. December execution and handoffs

December exam days are **21, 23, 27 and 30 December**. Schedule substantive decisions and live reviews around them. Run queued jobs or use brief confirmation checks on those days.

| Dates | Work and handoff | Done when |
|---|---|---|
| **10–12 Dec** | Farah verifies submission rules, inventories images and exports segment geometry. Raneem defines the shared schema and checks weather inventory. Alaa and Lina agree on reference sampling and adjudication. Aryam drafts mapping rules. Batool implements a baseline against a pilot schema. | Owners, dataset availability, reference protocol and submission assumptions are recorded. |
| **13–16 Dec** | Farah hands masked pilot composites to Aryam. Aryam produces sand maps for contrasting quarters and surfaces. Alaa and Lina annotate their assigned samples. Raneem joins weather and sand cover. Batool runs the persistence baseline from the pilot table. | One end-to-end forecast pair is traceable from geometry and inputs through target and score. Work estimates are updated. |
| **17–18 Dec** | Aryam freezes a mapping rule using development evidence. Lina assesses it on reserved samples. Raneem tables usable forecast pairs by corridor and quarter. Farah leads the supervisor scope decision. | There is an agreed corridor scope, a QA rule and evidence that chronological and spatial splits are feasible. |
| **19–22 Dec** | Assigned members run eligible corridor batches. Raneem builds and freezes the modeling table and split manifests. Batool validates baseline implementations on development data. Alaa and Farah write the introduction and data sections. | **22 Dec dataset freeze.** Unique keys, feature timestamps, test exclusions, coverage and counts are checked. |
| **24–26 Dec** | Batool chooses settings on 2024 validation data by 25 Dec and scores frozen 2025 test folds on 26 Dec. Raneem reproduces the run. Lina builds error figures and verifies high-error cases from saved outputs. | Frozen predictions, metric tables and run parameters are available to all writers. |
| **28–30 Dec** | By 28 Dec, all members deliver their section and Lina completes the error interpretation. Farah integrates the manuscript, Alaa checks citations, and Batool and Lina cross-check figures and numbers. Supervisors review the PDF by 29 Dec. Farah uploads and confirms the receipt by 30 Dec. | Submitted IEEE PDF, matching author metadata and saved submission receipt. |

### Step 1. Freeze geography and image processing

1. Export one segment layer and one buffer layer in suitable projected coordinates with stable corridor and segment IDs, chainage and actual length. Record the handling of short terminal segments and overlapping buffers.
2. Inventory Sentinel-2 L2A acquisitions by corridor, part and quarter. Record scene IDs and dates. Mask unsuitable pixels using the scene classification information and a documented policy. Record the native resolutions of the bands used and the working grid.
3. Choose a reproducible quarterly compositing rule. Record valid area and scene counts for every segment-quarter and retain source provenance. Test the workflow on different quarters and include areas with bright bare soil and built surfaces. [Sentinel-2 mission][s2] · [Sentinel-2 products][s2products]

### Step 2. Build and assess the observed target

1. Alaa records dated reference sources and annotation rules for sand, non-sand and uncertain cases. Divide reference samples by spatial or scene groups so nearby evidence does not appear in both development and assessment samples.
2. Aryam calibrates the sand-mapping rule using development evidence. Lina checks the frozen rule with reserved samples, evaluates confusion and agreement where suitable references exist, and logs uncertain cases. Where only the source satellite image supports interpretation, report the check as internal and acknowledge its limitations.
3. Compute sand cover as **100 × valid area mapped as sand ÷ total valid observed area**. Set low-coverage observations to missing using the rule approved at the pilot. Compare quarterly changes against reference checks and observation quality before treating them as a forecast signal.
4. Keep evaluation outcomes out of mapping calibration. Use an independently fixed rule or calibrate within each training fold when calibration learns from project data. If fold-specific mapping is needed, document it and compute all model comparisons within the same fold and target version. [MHEEL final report, §3.1.7][report]

### Step 3. Assemble the forecast panel

1. Aggregate historical ERA5-Land wind components, wind magnitude and directional summaries, temperature and rainfall. Add humidity derived from temperature and dew point if verified. Document units, precipitation handling, grid assignment and missingness.
2. Join features by segment and issue quarter. Include sand cover available by the issue cutoff and selected lags. Join the target by the **next calendar quarter**. If Q2 is missing, leave the Q1 forecast without a verified outcome.
3. Use fields for corridor, segment, issue quarter, target quarter, feature cutoff, mapped sand percent, valid coverage, source and QA status. Save one row per segment and issue quarter per target version, with a separate split manifest. Check duplicates, joins, allowed percent ranges and predictor timestamps.
4. Define a realistic forecast issue date and data-availability rule. Use only observations that would have been available by that cutoff. If product-release latency is unverified, describe the experiment as retrospective and state the assumed availability explicitly. [ERA5-Land][era] · [MHEEL final report, §3.1.8][report]

### Step 4. Fit and evaluate the models

1. Use chronological splits across the two configured corridors when coverage supports them: assign **2021–2023 target quarters** to training, **2024 target quarters** to validation and **2025 target quarters** to testing. Record actual eligible dates and segments. Any spatial holdout is secondary and must retain adequate training support.
2. Fit transformations on training only. Select model settings and any prediction clipping policy before opening test scores. Compare persistence with the approved regularized regression model, with and without weather. Include seasonal naïve on eligible matched rows. Compare all core models on the same rows and report counts and exclusions.
3. Save the observed target, baseline and model predictions, split, segment and quarter for each scored row. Compute primary MAE in percentage points. Include per-corridor errors, RMSE, and R² where defined. State that the primary design is chronological; do not claim transfer to an unseen corridor unless a separately supported spatial holdout is run.
4. Report whichever model performs best, including cases where persistence wins. Compare errors in quarters with substantial observed change. Discuss how uncertainty in the mapped target affects interpretation. [MHEEL final report, abstract][report] · [Forecasting benchmarks and time-series validation][fpp]

### Step 5. Decide submission scope on 18 December

| Evidence | Decision |
|---|---|
| Both paper corridors have credible mapped targets and usable development and test coverage | Proceed with the two-corridor chronological design. |
| One paper corridor lacks usable quarters | Do not silently substitute a broader-project corridor; agree on a revised paper design before test scoring and report actual domains and split counts. |
| One corridor passes and supports meaningful chronological evaluation | Use a single-corridor case study and update the title and claims accordingly. |
| Sand mapping or holdout coverage is insufficient | Defer the forecasting submission unless a confirmed later date makes a defensible experiment achievable. |

### Step 6. Write, audit and submit

Use the six-page IEEE template. Give priority to the target definition, validation design, compared baselines and measured results. Use one study-area map, a coverage table, a model and ablation table, and an error figure if space permits. State the research gap using the closest verified studies. Keep pavement obstruction and safety-effectiveness claims within the available evidence. Confirm authorship, affiliations, acknowledgments, corresponding author and registration obligations with the supervisors. Archive the final PDF, versioned dataset, run configuration, predictions and submission receipt. [Official CFP][cfp] · [IEEE template][ieee]

## 5. January to March

| Period | Six-person follow-through |
|---|---|
| **1–31 January** | Farah tracks the decision. Raneem and Batool archive the reproducible run. Alaa and Aryam prepare citation and mapping evidence. Lina preserves editable figures and key error cases. |
| **1–14 February, if accepted** | Farah assigns a reviewer-response matrix by owner. Alaa handles literature claims, Aryam target construction, Lina target QA and interpretation, Raneem data and split questions, and Batool model and metric questions. |
| **15–25 February, if accepted** | All owners verify their revisions. Raneem and Batool reconcile reruns against the paper. Farah coordinates supervisor approval, camera-ready submission, and registration or copyright steps stated in the acceptance instructions. |
| **1–24 March, if accepted** | Lina leads slides. Farah coordinates the presenter and backup. Alaa and Aryam prepare answers on the contribution and target reliability. Raneem and Batool prepare answers on leakage, baselines and performance. Rehearse by 20 March. |

[site]: https://www.intellisecai.org/
[cfp]: https://www.intellisecai.org/cfp.pdf
[ec]: https://easychair.org/cfp/IntelliSecAI2027
[portal]: https://easychair.org/conferences/?conf=intellisecai2027
[ieee]: https://www.ieee.org/conferences/publishing/templates.html
[report]: https://chatgpt.com/library?file_id=libfile_bacd2f5ca2188191aa5be06f7c14f728&account_id=personal
[slides]: https://chatgpt.com/library?file_id=libfile_3377b1aca9788191b5b7fe8c7132efce&account_id=personal
[s2]: https://sentiwiki.copernicus.eu/web/s2-mission
[s2products]: https://sentiwiki.copernicus.eu/web/s2-products
[era]: https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land?tab=overview
[fpp]: https://otexts.com/fpp3/tscv.html
