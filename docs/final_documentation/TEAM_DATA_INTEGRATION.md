# Team Data Integration — Inspection and Plan

**Scope:** documentation only (30 November 2026). The team archive in `incoming_team_data/` was inspected
read-only: nothing was modified, moved, extracted or executed, the team's pipeline was not run, and the
existing project (simulated dataset, agents, orchestrator, Decision Engine, dashboard, Stage 2 output) is
unchanged. **Update 30 Nov 2026:** the 15 Bharveli targets are now integrated with the six agents — see the final section of this document.

> The team data are **real satellite-derived** inputs and model outputs. The models that produced the
> targets and predictions are reported by the team itself as weak and unvalidated (§5). Nothing here is
> a verified discovery or a resource estimate.

---

## 1. File inventory and formats (3,549 files, 584 MB)

| Format | Files | Location |
|---|---|---|
| GeoTIFF | 1,755 | `areas/` (1,714), `processed/rasters/` (30), `raw/` (11) |
| JSON | 1,417 | `detector/sites/` (714), `manganese_ai/predictions/` (141), `agent_runs/` (110), area metadata, references, manifests |
| GeoJSON | 222 | area `targets`/`hotspots`/`workings`, `processed/vectors/`, Natural Earth boundaries |
| CSV | 146 | 141 per-prediction `summary.csv` + 5 tables |
| Parquet | 3 | `processed/tables/feature_table.parquet` (226,327 rows × 32), `detector/features.parquet` (675 × 129), `manganese_ai/dataset.parquet` (693 × 75) |
| Other | 6 | 3 ZIP (2 area uploads, USGS MRDS 137 MB), 1 XML, 1 `.py` (diagnostic script, not run), 1 `.pkl` (**not opened** — unpickling can execute code) |

**Folders:** `raw/`, `processed/` (Bharveli study area), `areas/` (43 area scans, 39 with summaries:
31 India, 5 USA, 2 Brazil, 1 South Africa), `detector/`, `manganese_ai/`, `pipeline_results/`,
`agent_runs/`, `reference/`, `manifests/`, `qa_reports/`.

**GeoTIFFs** (all 1,755 headers read): single-band float32, Deflate, tiled, NoData = NaN, 20 m pixels.
Bharveli (`raw/`, `processed/`): 529 × 548, EPSG:32644, origin (414880, 2421920). Areas: 301 × 301 or
201 × 201 in six UTM zones (EPSG 32643/32644/32645 in India; 32610/32612/32724 abroad).
Sources: Sentinel-2 L2A and Sentinel-1 RTC (Oct–Dec 2025), Copernicus DEM GLO-30.

## 2. The four team modules and their outputs

| Module | Key files | Output |
|---|---|---|
| **Satellite intelligence** | `raw/`, `processed/rasters/` (24 feature layers: 7 S2 bands, NDVI, albedo, ferric/ferrous iron, clay, oxide index, BSI, VV/VH/ratio/texture, elevation, slope, TPI, roughness, two lineament densities), `processed/tables/feature_table.parquet`, `areas/*/raw\|rasters\|stage`, `manifests/`, `qa_reports/` | Analysis-ready rasters and a per-pixel feature table with QC and provenance |
| **Reserve discovery** | `processed/vectors/prospectivity_targets.geojson` (15 Bharveli targets), `processed/rasters/prospectivity_*.tif`, `areas/*/{summary,targets,qc}.json` + `hotspots.geojson`, `manganese_ai/predictions/` (141), `detector/` + `manganese_ai/dataset.parquet` (training data: 238 Mn / 455 negative), `manganese_ai/ground_truth_deposits.csv` (701), `reference/mn_occurrences_*` + `mn_sources/` (USGS MRDS, OSM) | Ranked target polygons with score, uncertainty, area, priority and SHAP drivers; site predictions with probability, grade range and evidence |
| **Resource estimation** | `reference/resource_reference.json` | **No project estimates.** Only IBM-declared figures (e.g. MOIL Balaghat reserves 13.58 Mt and resources 11.29 Mt at 1-Apr-2024). Area summaries state tonnage and grade are "not estimable from satellite data" |
| **Production prediction** | `reference/production_panel.csv` (30 rows) | **No prediction model.** Official historical production (India, Madhya Pradesh, MOIL, Balaghat mine, FY2018–25), imports/exports, MOIL targets |

The team also produced **80 agent recommendation records** (`agent_runs/`; actions: geochemical
sampling 32, desk review 25, geological mapping 14, field verification 9; status: 63
PENDING_HUMAN_REVIEW, 17 NEEDS_MORE_EVIDENCE) with evidence lists, constraints and audit trails.

## 3. Missing geology vector data

The Bharveli QC report is **PASS_WITH_GAPS**: the check `geology_vectors_present` **failed** — *"No GSI
1:50k lithology/fault vectors available - structural features are DEM proxies only"*. The dataset
manifest lists the same known gaps: no GSI geology/fault map (Bhukosh login required), no public
geochemistry, geophysics or borehole data, and "spectral indices are broadband proxies; not mineral
identification". Consequences: lineament densities are DEM edge proxies, not mapped faults; there is no
magnetic data (Sentinel-1 SAR is not magnetics); 17 of 39 area scans have QC **FAIL**.

## 4. Model generalisation concern

`pipeline_results/pipeline_summary.json` reports ROC-AUC per step:

| Step | AUC test split | AUC India check set |
|---|---|---|
| Band ratios | 0.50 | 0.50 |
| PCA | 0.46 | 0.69 |
| SAM | 0.41 | 0.56 |
| CEM | 0.49 | 0.56 |
| Geology | **0.07** | 0.79 |
| **Fusion** | **0.93** | **0.31** |

A fused AUC of 0.93 on the random test split but 0.31 on the India check set (worse than chance) indicates
the model does not generalise to Indian deposits — consistent with spatial leakage between train and test
splits. The team's own labels agree: Bharveli targets are "relative prospectivity percentile (0–1);
uncalibrated; positive-unlabelled training" with model confidence "low (spatial validation weak)", and all
39 area summaries rate reliability **LOW (31)** or **VERY LOW (8)** — "treat hotspots as hypotheses only".

## 5. Predictions using proxied satellite features

All **3 of 3** predictions in `pipeline_results/` carry the note *"Satellite fetch unavailable – features
proxied from nearest training site"*, i.e. they were scored on another site's features, not on imagery of
the requested location. None of the 141 `manganese_ai/predictions` records carries this note. 39 of 714
detector sites failed to download (33 network errors, 6 empty/incomplete data).

**Contradictory repeat predictions.** The 141 predictions cover only 29 locations; 22 were predicted more
than once and 10 differ by more than 0.3 in probability. Example: the *control (no Mn)* site in Rajasthan
(26.95 N, 70.85 E) was predicted 19 times with probabilities from 0.12 to 0.99; the Ukwa mine (21.9661 N,
80.467 E) appears as 0.99 / "35–50 % Mn" in one record and 0.245 / "< 15 % Mn" in another.

**Approved de-duplication rule** (to be implemented in Phase 1; outcome computed read-only):
- Current prediction = the latest **valid** Stacking-Ensemble record per location (valid = not
  `OUT_OF_DISTRIBUTION`); ordering by the timestamp in `prediction_id` (`PRED_YYYYMMDD_HHMMSS_…`), all
  records share `dataset_version = d6-manganese-ai-v2.0`.
- All other records are kept as history; missing or tied timestamps are flagged for review, never guessed.
- Result: **27 locations** get a current prediction (14 LOW_PROSPECTIVITY, 7 POTENTIAL_MANGANESE,
  6 UNCERTAIN); **2 locations** have no valid Stacking-Ensemble record → flagged for review; **0** timestamp
  ties; **114** historical records preserved.

## 6. Recommended integration with the existing system

**What the six agents need vs what the team provides.** The agents require 16 fields per location. The
team data supply only coordinates and a prospectivity-like score with model uncertainty. Grade, tonnage,
magnetic intensity, iron %, depth, production and demand per location are **absent**; zone and rock names
do not match the agents' fixed category lists. Feeding team data into the current pipeline would require
inventing values, so it is **not** recommended.

**Recommended design (keeps simulated and real data separate):**

| Component | Integration |
|---|---|
| New loader `integration/team_data_loader.py` (Phase 1) | Read-only adapter producing labelled tables: `team_targets` (15 Bharveli targets + area targets/hotspots with QC and reliability), `team_predictions` (current + history per §5 rule), `known_deposits` (701 ground truth + 129 Indian MRDS with correction status), `official_reference` (IBM reserves, production panel), `team_agent_recommendations` (80), `provenance` (manifests, QC, licences). Schema checks; missing data reported, never filled |
| Six agents (Phase 2) | Optional real-evidence fields with explicit "missing" markers so the Data Validation Agent can accept partial real records instead of halting; Geological Analysis can use spectral/structural evidence; Resource Assessment and Production Risk stay simulated until assays, drillholes and site-level production exist |
| Orchestrator (Phase 2) | Second data source (`source = team_real`) processed separately from the simulated dataset; reports labelled by source |
| Decision Engine (Phase 2) | Rank team targets only on supported criteria (prospectivity, uncertainty); unsupported criteria handled by the existing missing-evidence logic (component excluded, target `REVIEW_REQUIRED`) |
| Dashboard (Phase 1 page, Phase 2 overlays) | New "Team Satellite Intelligence" page: targets/hotspots/deposits map, QC and reliability badges, current vs historical predictions with a consistency warning, official reserve/production context, team recommendations next to Human Review. Raster overlays need a GeoTIFF reader (not installed) and reprojection from six UTM zones |
| Human review | Unchanged: mandatory for every target; `drilling_authorised` stays false. Team recommendations already carry `PENDING_HUMAN_REVIEW` |

## 7. Limitations and future integration steps

**Limitations:**
- Team models: weak generalisation (§4), uncalibrated scores, low/very-low reliability, contradictory
  repeat predictions, proxied features in `pipeline_results` (§5).
- No geology vectors, geochemistry, geophysics, boreholes or assays (§3); no project resource estimates or
  production model (§2).
- Mixed coordinate systems; manifests reference absolute `D:\capstone_project\…` paths.
- Licences require attribution: Copernicus Sentinel/DEM, OpenStreetMap (ODbL), USGS MRDS, Natural Earth.

**Future steps (after submission):**
1. Phase 1 — loader, de-duplication (§5), dashboard page and tests; no change to existing logic.
2. Phase 2 — partial-evidence schema for the agents, second orchestrator source, Decision Engine ranking
   on supported criteria, raster overlays (requires approval to install a GeoTIFF library).
3. Ask the team for: spatially blocked validation (e.g. leave-region-out) to confirm or refute the 0.31
   India AUC; GSI geology vectors; any assays or drillhole data to enable genuine resource estimation.
4. Re-assess Stage 2 synthetic generation once real features are integrated (currently trained on the
   simulated seed only).

## Upgrade (30 November 2026): what is now implemented

| Planned item | Status |
|---|---|
| Read-only loader for the Bharveli targets | **Done** — `integration/bharveli_adapter.py` (geometry, ranges, duplicates, missing values, bbox, polygon-area cross-check, SHA-256 provenance) |
| Six agents accept real partial evidence | **Done** — additive `_run_real()` in all six agents; missing evidence reported, never filled |
| Second orchestrator data source | **Done** — `ManganeseOrchestrator(mode="REAL_BHARVELI")`; reports in `outputs/real_bharveli/` |
| Decision Engine on supported criteria only | **Done** — `decision_engine/real_mode.py` |
| Dashboard real-data pages | **Done** — Exploration Map, Target Ranking, Target Analysis, real tabs on 7 existing pages, Data Quality & Provenance |
| De-duplicated 141 predictions, area scans, team agent records, raster overlays | **Not done** (future work) |

Result of the adapter on the real file: 15/15 targets valid, 0 errors, 0 warnings; recomputed polygon areas agree
with `area_ha` within 0.12 %. Data Validation Agent quality score 90/100 (the only penalty is the team's failed
`geology_vectors_present` QC check).
