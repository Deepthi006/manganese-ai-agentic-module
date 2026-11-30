# Limitations and Future Work

This document separates what is **implemented and verified** from what is **limited, incomplete or
pending**. It is intended to be read together with `TESTING_REPORT.md`. (Updated 30 November 2026
for the Stage 2 verification.)

---

## 1. Current system limitations

### 1.1 Decision support only
- The system ranks and explains; it does not make decisions. Every target and recommendation
  requires human geological review, and `drilling_authorised` is always false. There is no
  authorised geological approval workflow, so the software can never authorise field work.
- An `APPROVE` review decision means *approved for further investigation planning* only.

### 1.2 Scoring methodology
- Decision Engine weights (0.30 / 0.30 / 0.15 / 0.25) and sub-weights, normalisation bounds (e.g.
  10–46 % Mn grade scale, 25 Mt contained-Mn cap) and tier thresholds (65 / 40) are **initial
  experimental values**. They have not been calibrated against real exploration outcomes.
- Tier counts depend strongly on these choices: the baseline scenario gives 0 PRIORITY targets,
  while the `risk_averse` scenario gives 31.
- Resource uncertainty is used twice: in the resource-confidence criterion and inside the
  operational/data part of the Production Risk Agent's score (the agent formula was kept unchanged).
- Two Decision Engine inputs remain dataset-dependent because they come from existing agents: the
  zone geological score (computed from the zones' records) and the supply-gap part of the risk score
  (normalised by the run's maximum demand).
- The Stage 4 Exploration Decision Agent normalises by dataset maxima, so its scores are relative to
  the run; it also treats a value of 0 as missing for some fields (`value or default`) and computes
  an unused `risk_max`. These were documented, not changed, to preserve the working Stage 4 module.
- Uncertainty ranges are a simple symmetric band (base × (1 ± uncertainty/100)), not a
  geostatistical estimate. Resource categories are simulated labels, **not JORC-compliant**.

### 1.3 Software and configuration
- `requirements.txt` pins older versions (NumPy 1.26.4, pandas 2.2.2, SDV 1.11.0, CTGAN 0.9.1,
  etc.) that differ from the verified environment (NumPy 2.3.3, pandas 2.3.3); `pytest` is not
  listed. The pinned set has not been tested.
- **[FIXED 30 Nov 2026 — provenance now read from the `data_source` column]** The orchestrator labelled every run's `source` as `external` (it checks for an upper-case
  `SIMULATED` in a lower-case path) and, for in-memory datasets, records the default dataset path in
  its report. The dashboard detects such mismatches and skips those reports.
- The Stage 4 test suite rewrites three `TEST-*.json` files in `outputs/reports/` on every run, and
  uses a class-fixture pattern that pytest 10 will remove (4 deprecation warnings).
- There is no dedicated Stage 3 test file; agent unit tests are inside the Stage 4 file.
- `README.md`'s folder-structure diagram is from the planning phase and lists files that do not
  exist (e.g. `orchestrator/agent_orchestrator.py`, `generative/synthetic_data_pipeline.py`,
  `decision_engine/ranking_engine.py`, `dashboard/app.py`, `docs/architecture_diagram.md`,
  `tests/test_stage3_agents.py`); the empty `orchestrator/` and `generative/` packages are
  placeholders. The stage table and dashboard section of the README are current.
- On Windows, piping console output requires `PYTHONIOENCODING=utf-8` because some report text
  contains characters such as "≥".
- Running `data_generation/simulate_dataset.py` overwrites the dataset with new timestamps.
- The dashboard was verified programmatically and over HTTP; no visual browser review or
  screenshots were produced in Stage 7.

## 2. Simulated dataset limitations

- All 500 records are artificially generated (seed 42) within bounding boxes of five named Indian
  manganese-bearing zones. Coordinates are not real survey points.
- Grades, tonnages, uncertainty, production and demand are statistical inventions. The maximum
  simulated Mn grade is 31.95 %, below the 35 % threshold that the agents treat as high grade, so the
  dataset contains no "economic prospect" under the agents' own rule.
- The dataset has no missing values, duplicates or anomalies, so several robustness paths
  (anomaly gating, missing-evidence handling) are exercised only by unit tests with modified data.
- No terrain, infrastructure, environmental, social or regulatory factors are modelled.
- **Stage 1 fixed-seed artefacts:** `truncated_normal()` reuses the same seed on every call, so iron
  content and depth are perfectly rank-correlated (Spearman 1.0), and within each grade cluster Mn
  grade is an exact linear function of iron (18.796 or 32.346 − 0.15 × iron). This narrows the grade
  clusters (13.2–18.4 % and 26.8–31.9 %) and caps grade at 31.9 %. Stage 1 was deliberately not
  modified; the artefacts are inherited by everything trained on it.

## 3. Stage 2 — synthetic data generation (implemented; verified against the simulated seed)

| Item | Status |
|---|---|
| Environment | Separate venv `mn-stage2` (SDV 1.11.0, CTGAN 0.9.1, PyTorch 2.2.2 CPU, NumPy 1.26.4) |
| Default strategy | `zone_hierarchical` — meets all 17 approved acceptance criteria (see `TESTING_REPORT.md` §10) |
| Alternatives kept for comparison | `single` (fails most zone/rock criteria), `zone_conditional` (fails boundary mass 2.2 %, gap share, grade KS, grade–prospectivity, rock criteria) |
| Output | 500 rows, 19 columns, `data_source = SYNTHETIC`, byte-reproducible |
| Stage 2 tests (mn-stage2) | 55/55 main suite, 38/38 `zone_hierarchical`; 30/31 `zone_conditional` (its own boundary test fails, as expected) |
| CTGAN comparison | **Postponed** (not run) |

**Limitations of the Stage 2 output:**
- "Verified" means fidelity to the SIMULATED seed under the approved criteria. It says nothing about
  real geology; synthetic records inherit every limitation of the simulated data (§2), including
  the Stage 1 artefacts.
- The model cannot extrapolate: every value stays within each zone's observed range.
- Grade clusters, rock effects and spreads are detected by data rules tuned to this dataset's
  structure; on data without that structure the corresponding steps fall back (tested on
  artificial data), but behaviour on real data is untested.
- Informational deviations: Ferruginous Quartzite magnetic mean +15.6 nT (tolerance 22.3) and
  Metasediment +17.0 nT; Metasediment magnetic SD 75.2 vs 62.4; 3/11 numeric columns differ
  detectably (KS p < 0.05); acceptance rate of rejection sampling 42–50 %.
- The boundary-mass criterion (≤ 2 %) is stricter than the simulated data itself (3.2 % by the same
  measure; an ideal resampling of the original rows meets it only 7.3 % of the time).
- The Decision Engine run on the synthetic data shows MODERATE (not HIGH) ranking robustness.
- Warnings: SDV recommends saving metadata to JSON; missing "⚠" glyph in plot titles; one
  tight-layout warning on the quality-summary plot.

## 4. Integration limitations (other team modules)

- Outputs from the Remote Sensing, Geochemistry, Geophysics and Socio-economic modules were not
  available. Their column mappings exist only as a specification in `schemas/integration_schema.json`.
- The loader referenced there (`data_generation/integrate_real_data.py`) and the drop folders
  (`data/real/...`) have **not** been implemented.
- The dataset columns that stand in for partner evidence (e.g. `magnetic_intensity_nT`,
  `prospectivity_score`, `expected_demand_kt_yr`) are simulated, so cross-module consistency could not
  be tested.

## 5. Future improvements

1. **Extend Stage 2:** run the optional CTGAN comparison; save SDV metadata to JSON; reduce the
   remaining low-magnetic-rock bias (e.g. per-rock range limits); evaluate an SDV 2.x upgrade to
   allow a single NumPy-2 environment.
2. **Real-data integration loader:** implement `integrate_real_data.py` following the integration
   schema (unit conversion, e.g. ppm → %, column mapping, provenance labels) and validate partner
   data with the existing Data Validation Agent.
3. **Calibrate the Decision Engine** with domain experts: elicit weights (e.g. AHP), set
   grade/tonnage bounds from real deposit statistics, and validate rankings against known outcomes.
4. **Better uncertainty modelling:** Monte Carlo or geostatistical (kriging-based) ranges instead of
   a symmetric band; propagate uncertainty into the ranking (probability of being in the top N).
5. **Reduce double counting** of resource uncertainty between the confidence and risk criteria.
6. **Testing and maintenance:** add a dedicated Stage 3 test file, make the Stage 4 tests write to a
   temporary folder, update the class fixtures for pytest 10, strengthen the partial-failure test,
   align `requirements.txt` with a verified environment and add `pytest`.
7. **Dashboard:** user authentication and reviewer roles, a formal multi-step geological approval
   workflow (still separate from software), report export to PDF, and visual regression screenshots.
8. **Optional LLM explanations:** natural-language summaries layered *on top of* the deterministic
   evidence (never replacing the scoring), with the dashboard still fully functional without an API.

## 6. Possible use of real geological and satellite data

- **Satellite remote sensing** (e.g. multispectral or hyperspectral imagery) could supply spectral
  manganese/iron-oxide indices and lineament density, mapped to `prospectivity_score` and to new
  features as the integration schema describes.
- **Geochemical assays** would replace simulated grades (`mn_ppm` → `manganese_grade_pct` by
  dividing by 10 000).
- **Geophysical surveys** would replace simulated magnetic intensity and depth estimates.
- **Market and production statistics** would replace simulated demand and production.
- Any real data must keep its provenance label (`data_source`), pass the Data Validation Agent, and
  remain subject to mandatory human geological review. Real results would still be decision support,
  not resource certification.

## Upgrade (30 November 2026): limitations of the real-data integration

- Only the 15 Bharveli prospectivity targets are integrated. The 141 team predictions (and the approved
  de-duplication rule), area scans and team agent records are documented but **not yet** loaded.
- The team scores are nearly equal (0.930–0.942), so the composite ranking is separated mainly by distance to the
  known working (brownfield preference) and the two sub-scores. This is a documented design choice, tested by the
  sensitivity analysis (minimum Spearman 0.99 under ±20 % weight changes).
- Monte-Carlo uncertainty perturbs only the prospectivity score (the only field with a stated uncertainty).
- SHAP values are only available for each target's top 5 positive and top 3 negative drivers; importance is over
  reported drivers only, in model output units.
- Resource and production risk cannot be assessed at target level without drilling, assays and production; the
  agents say so (PARTIAL) instead of estimating.
- Screenshots were not produced (no browser automation available); visual checks are manual.
- Future: load the de-duplicated team predictions, area scans and raster overlays; ingest drilling tables via the
  Resource Assessment Agent's data contract; obtain GSI geology vectors; spatially blocked model validation.
