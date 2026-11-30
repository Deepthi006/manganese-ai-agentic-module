# Final Project Report

## Multimodal AI-Based Manganese Exploration, Resource Estimation and Supply Risk Assessment
### Module: Agentic AI and Generative AI

B.Tech Computer Science — Capstone Project · Final report (Stage 7) · 29 November 2026

> **Important.** All results in this report were obtained from a SIMULATED dataset created for
> academic demonstration. They are not real field discoveries, not JORC-compliant resource
> estimates and not market forecasts. The system is decision support only and never authorises
> drilling. Stage 2 (SDV synthetic data generation) is **implemented and its output verified
> against the simulated seed dataset** (updated 30 November 2026). That verification measures
> fidelity to simulated data only; it is not a validation against real manganese deposits. The
> optional CTGAN comparison has been postponed (not run).

---

## 1. Abstract

This report presents the Agentic AI and Generative AI module of a multimodal manganese exploration
project. The module provides a reproducible simulated dataset of 500 exploration locations, six
deterministic specialist agents, an orchestrator that runs them with dependency ordering,
parallelism and failure handling, a transparent multi-criteria Decision Engine, and a Streamlit
dashboard with a persistent human review workflow. The Decision Engine separates a purely
geological prospectivity score from a strategic priority score, decomposes production risk into
supply shortage and operational/data risk, reports resource-uncertainty ranges, generates
evidence-based recommendations, and measures ranking sensitivity to its experimental weights. A
generative component produces 500 synthetic records with SDV: a two-level "zone_hierarchical"
GaussianCopula (per-zone models on pooled, data-driven grade-cluster and rock-effect transforms)
meets all 17 approved fidelity criteria against the simulated seed and is byte-reproducible.
In final testing (after the 30 November 2026 real-data upgrade) the main environment passed 339 tests with 38 SDV-dependent skips and no failures;
in the Stage 2 environment the 55-test Stage 2 suite and 38 strategy tests passed, and one test of a
comparison strategy failed as expected. A 53-check end-to-end integration test passed, including
independent re-derivation of every score. On the simulated data, no location reached the PRIORITY
tier under the baseline configuration because the highest simulated manganese grade (31.95 %) is
below the high-grade level. Human review remains mandatory for every target.

## 2. Introduction

Manganese is critical for steel making and is increasingly used in battery chemistries. Choosing
where to explore requires combining geological, geochemical, geophysical, resource and market
evidence, each with its own uncertainty. The capstone project divides this problem into five
modules: remote sensing, geochemistry, geophysics, socio-economic/market analysis, and the
Agentic AI and Generative AI module described here. This module is responsible for data generation,
agent-based analysis, transparent decision support and the user interface. Because the partner
modules' outputs were not available, the module works on a simulated dataset whose columns stand in
for their evidence, with a schema prepared for later integration.

## 3. Problem statement

Exploration evidence is usually fragmented, and decisions are hard to compare, explain and audit.
Specifically:

1. Many candidate locations must be compared consistently.
2. Decision makers need to see *why* a location is ranked highly.
3. Resource estimates carry uncertainty that should be visible.
4. Supply risk (demand versus predicted production) should be considered without distorting the
   geological assessment.
5. Automated tools must not replace qualified human judgement, and must never authorise drilling.

## 4. Project objectives

| Objective | Status |
|---|---|
| O1 Simulated, documented and reproducible manganese dataset | Implemented (Stage 1) |
| O2 Synthetic data generation with SDV and quality evaluation | Implemented; output verified against the simulated seed (Stage 2). CTGAN comparison postponed (not run) |
| O3 Six specialist agents with transparent rule-based logic | Implemented (Stage 3) |
| O4 Orchestration with critical validation, parallel analysis, audit log and JSON report | Implemented (Stage 4) |
| O5 Transparent Decision Engine with breakdowns, uncertainty, risk, recommendations, sensitivity | Implemented (Stage 5) |
| O6 Interactive dashboard with downloads and persistent human review | Implemented (Stage 6) |
| O7 Final testing, integration verification and documentation | Implemented (Stage 7) |

## 5. Proposed methodology

The module was built in seven stages, each verified before the next:

1. **Simulation (Stage 1).** Generate 500 records across five zones with zone-specific grade biases,
   truncated-normal distributions, exploration stages, and derived production/demand and a supply
   risk flag (seed 42). Run quality checks and save metadata.
2. **Generative AI (Stage 2).** Train SDV GaussianCopula synthesizers on the simulated features,
   sample and post-process synthetic records, and evaluate them against approved fidelity criteria.
   Iterations: a single copula lost zone structure (Vizag ranked highest; 18.8 % of coordinates
   inside their zone); one copula per zone restored zones but spread grade into the empty gap
   between the two grade clusters; the final two-level `zone_hierarchical` model removes category
   effects (grade clusters, rock type, rock-specific spread, cluster effect on prospectivity) with
   pooled, data-driven rules before fitting per-zone copulas, and samples exact zone and cluster
   quotas with range rejection instead of clamping.
3. **Specialist agents (Stage 3).** Encode each analysis task as an agent with a common interface and
   deterministic rules.
4. **Orchestration (Stage 4).** Run agents in dependency order with parallel independent steps, halt
   on critical validation failure, and record an audit trail.
5. **Decision Engine (Stage 5).** Combine agent outputs with a weighted-sum multi-criteria method
   using fixed normalisation bounds; decompose risk; add uncertainty ranges, gating rules,
   recommendations and sensitivity analysis.
6. **Dashboard (Stage 6).** Present results and run the pipeline from a web interface; record human
   review decisions persistently.
7. **Verification (Stage 7).** Re-run all tests, perform end-to-end integration testing with
   independent re-derivation of formulas, verify the dashboard, and document the system.

Design principles throughout: transparency (no hidden models; every score decomposes), reuse (later
stages call earlier modules rather than re-implementing them), honest labelling of simulated data
and experimental weights, and mandatory human review.

## 6. System architecture

```
Simulated dataset (500 × 19 CSV)  ─or─  CSV / JSON upload
                 │
                 ▼
 Stage 4 Orchestrator (engine/orchestrator.py)
   1  Data Validation Agent        (critical; halts on failure)
   2  Geological │ Resource │ Production Risk agents   (parallel threads)
   3  Exploration Decision Agent
   4  Recommendation & Explanation Agent
                 │  pipeline_result: 6 agent results, audit log, 7-section report
                 ▼
 Stage 5 Decision Engine (decision_engine/)
   inputs → scoring → uncertainty → risk report → sensitivity → recommendations
                 │  decision report (JSON) + ranked targets (CSV)
                 ▼
 Stage 6 Streamlit dashboard (app.py, dashboard/)
   services (logic adapters) → views (10 sections) → SQLite human review store
```

Full details, including diagrams and input/output formats, are in `SYSTEM_ARCHITECTURE.md`.

## 7. Agent descriptions

All agents extend `BaseAgent` and return an `AgentResult` (status, outputs, errors, warnings,
timestamp, duration, input summary).

1. **Data Validation Agent (critical).** Checks 16 required columns, numeric types, missing values,
   duplicates, value ranges, valid categories, logical consistency (e.g. the supply-risk flag must
   match demand > production) and a minimum of 10 rows, then computes a quality score. A failure or a
   quality score below 50 % stops the pipeline.
2. **Geological Analysis Agent.** Computes per-zone statistics, ranks zones by a composite geological
   score (mean grade, mean prospectivity, high-grade share, magnetic intensity), summarises rock types
   by manganese-hosting potential, detects anomalous records and classifies grade bands.
3. **Resource Assessment Agent.** Computes contained manganese (tonnage × grade), confidence-adjusted
   tonnage, simulated Measured/Indicated/Inferred categories from uncertainty, an indicative value
   and an economic-potential flag.
4. **Production Risk Assessment Agent.** Computes the supply gap (demand − production), assigns
   CRITICAL/HIGH/MEDIUM/LOW levels and a composite risk score combining gap, uncertainty and
   exploration-stage risk.
5. **Exploration Decision Agent.** Produces the Stage 4 ranking from prospectivity, resource quality
   and inverted risk, with PRIORITY/PROMISING/LOW_PRIORITY tiers and a stage-specific next action.
6. **Recommendation and Explanation Agent.** Uses deterministic templates to produce an executive
   summary, location recommendation cards, portfolio actions, risk alerts, data-quality notes and
   mandatory caveats.

## 8. Agent orchestration

`ManganeseOrchestrator.run()` loads the dataset, runs the Data Validation Agent and stops with
status `FAILED` if it fails. It then runs the Geological, Resource and Production Risk agents in a
thread pool, passes their outputs (plus the validation output) to the Exploration Decision Agent,
and passes everything to the Recommendation Agent. A failing non-critical agent is recorded and its
outputs are replaced by an empty dict downstream, giving an overall `PARTIAL` status. The result
contains all six agent results, an audit log, a seven-section final report with a disclaimer, and
timing. `save_report()` writes it as JSON.

## 9. Decision Engine and scoring methodology

**Inputs.** The engine reads the actual agent outputs from a Stage 4 result and joins them with the
dataset on `location_id`. It refuses failed or inconsistent inputs (for example a report produced
from a different dataset).

**Two scores.**
- *Geological prospectivity* (0–100) = 100 × (0.60 · prospectivity/100 + 0.25 · zone geological
  score/100 + 0.15 · host-rock potential). Production risk never enters this score.
- *Strategic priority* (0–100) = 100 × (0.30 · geological potential + 0.30 · resource quality +
  0.15 · resource confidence + 0.25 · production/supply risk criterion).

These are **initial experimental weights**, clearly labelled as not scientifically validated, and
can be changed through configuration or scenario presets.

**Normalisation.** Fixed bounds are used (e.g. grade scaled from 10 % to 46 % Mn, contained Mn on a
log scale capped at 25 Mt), so a location's score does not depend on the other rows in a run.

**Risk decomposition.** The Production Risk Agent's score is split, using the agent's own constants,
into supply-shortage points and operational/data-risk points that add back to the original score.
Operational/data risk always lowers priority. Supply shortage raises strategic priority by default
(a shortage makes new supply more valuable); it can instead lower priority (reproducing Stage 4
exactly) or be ignored.

**Tiers and gating.** PRIORITY ≥ 65, PROMISING ≥ 40. Anomalous records, highly uncertain Inferred
resources that would be PRIORITY, and targets with missing evidence become `REVIEW_REQUIRED`.
Missing evidence is excluded rather than invented.

**Other outputs.** Low/base/high ranges for tonnage and contained Mn; a production-risk report by
zone and by stage; recommendation cards that cite each criterion's contribution in points;
portfolio recommendations; ±20 % weight sensitivity using Spearman correlation and top-10 overlap;
and a comparison with the Stage 4 ranking. Every target and recommendation carries
`human_review_required: true` and `drilling_authorised: false`.

## 10. Streamlit dashboard

The *MANGANESE EXPLORATION INTELLIGENCE SYSTEM* (`streamlit run app.py`) has a dark charcoal/navy
theme with orange and green accents, sidebar navigation and Plotly charts. Its ten sections are:

1. **Overview:** KPIs, shortage/surplus summary, geographic map, tier/risk/zone charts.
2. **Dataset Management:** default SIMULATED dataset or CSV/JSON upload, profiling, validation with
   the Data Validation Agent, processed-data download.
3. **Generative AI:** Stage 2 module inspection, dependency status and the 17 acceptance criteria
   evaluated from the saved quality report; shows `VERIFIED_AGAINST_SIMULATED_SEED` only when all pass.
4. **Geological Analysis:** formations, indicators, prospectivity, rock types, anomalies.
5. **Resource Assessment:** grade, tonnage, contained Mn, categories, confidence, uncertainty ranges.
6. **Production Risk:** production vs demand, gap, risk levels, zone and stage comparisons.
7. **Agentic AI Control Centre:** Run Analysis with live progress, agent status, outputs, audit log;
   duplicate runs blocked.
8. **Decision Engine:** ranked targets, score breakdowns, reasons, sensitivity, scenario re-scoring.
9. **Recommendations & Reports:** recommendations with evidence, warnings, downloads.
10. **Human Review:** explicit, persisted decisions (PENDING_HUMAN_REVIEW, APPROVE,
    NEEDS_MORE_EVIDENCE, REJECT); drilling authorisation is blocked at database level.

The dashboard re-uses the existing modules through a service layer that contains no Streamlit code,
and it works without any paid LLM API.

## 11. Implementation details

| Component | Location | Python files | Lines |
|---|---|---|---|
| Specialist agents | `agents/` | 8 | 1 692 |
| Orchestrator | `engine/` | 2 | 554 |
| Decision Engine | `decision_engine/` | 9 | 1 622 |
| Dashboard | `app.py`, `dashboard/` | 24 | ≈ 2 790 |
| Generative AI (Stage 2) | `generative_ai/` | 5 | 2 120 |
| Data simulation | `data_generation/` | 2 | 418 |
| Tests | `tests/` | 8 | 2 913 |

Technologies: Python 3.11, pandas, NumPy, Streamlit 1.50, Plotly 6.3, SQLite, pytest 9.2 and
Streamlit AppTest. Command-line runners: `run_stage4.py`, `run_stage5.py`, `verify_stage1.py`.
Outputs are written to `outputs/reports/`, `outputs/decision_engine/` and `outputs/human_review/`.

## 12. Testing and results

Results as of 30 November 2026 (Stage 2 suites run in the `mn-stage2` environment; all others in the
main environment):

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| Stage 1 — dataset | 25 | 0 | 0 |
| Stage 2 — main suite (mn-stage2) | 55 | 0 | 0 |
| Stage 2 — `zone_hierarchical` strategy (mn-stage2) | 38 | 0 | 0 |
| Stage 2 — `zone_conditional` comparison strategy (mn-stage2) | 30 | 1 | 0 |
| Stage 4 — orchestration (incl. 9 individual-agent tests for Stage 3) | 48 | 0 | 0 |
| Stage 5 — Decision Engine | 68 | 0 | 0 |
| Stage 6 — dashboard | 87 | 0 | 0 |

The one failure is the comparison strategy's own boundary-mass test (2.2 % > 2 %); that strategy is
not the default. In the main environment the complete suite now gives 339 passed, 38 skipped (SDV not
installed there), 0 failed.

**Stage 2 acceptance (saved `zone_hierarchical` dataset):** all 17 criteria met — exact zone counts
and per-zone grade-cluster counts; zone means within 3 SE; zone ranking identical to the original
(Spearman 1.0); boundary mass 1.6 % (≤ 2 %); 0 % of grades in the empty cluster gap; grade KS 0.044;
grade–prospectivity correlation 0.742 (original 0.720); every rock type's magnetic and prospectivity
mean within 3 SE; high-magnetic rock group correlation 0.803; 100 % of coordinates inside their zone.
SDV quality score 92.7 %. The output is byte-reproducible, passes the Data Validation Agent (100 %)
and runs through the orchestrator and Decision Engine.

A 53-check end-to-end test confirmed that all six agents run successfully, that outputs pass
correctly between agents (each agent re-run directly reproduced the orchestrator's outputs), that
agent and Decision Engine scores match independent re-derivations of the documented formulas
(maximum difference 0.0017 points), that rankings are deterministic, and that the dashboard displays
the actual module results. The dashboard server started successfully and served all routes (sixteen after the real-data upgrade).

**Simulated results (baseline):** data quality 100 %; top geological zone Bastar_Craton; 102
Measured, 156 Indicated and 242 Inferred locations; total simulated contained Mn 840.94 Mt
(illustrative range 490.46–1191.41 Mt); risk levels 50 CRITICAL, 92 HIGH, 115 MEDIUM, 243 LOW;
Stage 5 tiers 0 PRIORITY, 216 PROMISING, 284 LOW_PRIORITY; top target MN-LOC-0436 (strategic
priority 63.1); ranking robustness to ±20 % weight changes HIGH (minimum Spearman 0.9949); Spearman
correlation with the Stage 4 ranking 0.8232. These figures describe the simulated data only.

Detailed results are in `TESTING_REPORT.md`.

## 13. Limitations

- Stage 2 fidelity is measured against simulated data only; synthetic records inherit the simulated
  data's limitations, including Stage 1 fixed-seed artefacts (iron and depth perfectly rank-correlated;
  grade exactly linear in iron within each cluster). Informational deviations remain (e.g. low-magnetic
  rock means up to +17 nT); the CTGAN comparison has been postponed (not run); Stage 2 needs its own NumPy < 2
  environment.
- All data are simulated; partner-module outputs and the real-data loader are not available.
- Decision Engine weights, bounds and thresholds are experimental and uncalibrated; tier counts
  change substantially between scenarios (0 PRIORITY in the baseline, 31 under `risk_averse`).
- Uncertainty ranges are illustrative symmetric bands; resource categories are not JORC-compliant.
- `requirements.txt` pins versions that differ from the verified environment and omits `pytest`.
- Minor known issues in earlier stages are documented but intentionally not changed (for example
  the orchestrator's `source` label and dataset-relative normalisation in the Stage 4 decision agent).

The complete list is in `LIMITATIONS_AND_FUTURE_WORK.md`.

## 14. Future scope

Run the optional CTGAN comparison for Stage 2; implement the real-data integration loader for the four partner
modules; calibrate weights with domain experts; replace symmetric uncertainty bands with Monte Carlo
or geostatistical methods; add a dedicated Stage 3 test suite and align dependency pins; add
authentication and a formal geological approval workflow to the dashboard (kept separate from
software decisions); and, optionally, add LLM-generated explanations on top of the deterministic
evidence.

## 15. Conclusion

The Agentic AI part of the module is implemented and verified end to end: a simulated dataset
feeds six specialist agents through an orchestrator, a transparent Decision Engine converts their
outputs into explained rankings with uncertainty and risk information, and a Streamlit dashboard
lets users run the pipeline, inspect evidence, download reports and record human review decisions.
All main-environment tests passed and the 53-check integration test passed. The design keeps every
score explainable and keeps humans in control: no target is ever authorised for drilling by the
software. The Generative AI part is implemented: the simulated dataset is finished, and the
`zone_hierarchical` SDV generator produces reproducible synthetic data that meets every approved
fidelity criterion against the simulated seed. This is fidelity to simulated data, not evidence about
real deposits. Integrating real partner-module data, and optionally comparing CTGAN, are the next steps.

## Upgrade (30 November 2026): real Bharveli integration — summary of results

The six agents now run in two explicit modes: **SIMULATED/SYNTHETIC** (original tabular code, unchanged) and
**REAL_BHARVELI** (additive `_run_real()` methods). In real mode they process the 15 real team targets from
`incoming_team_data/processed/vectors/prospectivity_targets.geojson` through a validated, read-only adapter
(`integration/bharveli_adapter.py`), coordinated by the existing orchestrator (`mode="REAL_BHARVELI"`) and a
transparent real-mode Decision Engine (`decision_engine/real_mode.py`). No grade, tonnage, reserve or production
value is invented: the Resource and Production Risk agents report this evidence as unavailable (status PARTIAL).

| Agent | Real-mode output (actual run) | Status |
|---|---|---|
| 1 Data Validation | 15/15 targets valid, 0 duplicates, quality score 90/100, evidence-availability matrix | SUCCESS |
| 2 Geological Analysis | per-target explanations; structure (DEM lineaments) carries 62 % of |SHAP|; top driver `ene_lineament_density` | SUCCESS |
| 3 Resource Assessment | grade/tonnage UNAVAILABLE for all targets; official MOIL mine figures shown as context only; drilling data contract | PARTIAL |
| 4 Production Risk | target level NOT APPLICABLE; official import dependence 62 % (FY 2022-23); simulated data not used | PARTIAL |
| 5 Exploration Decision | 15 targets ranked; TGT_001 first (0.9479) | SUCCESS |
| 6 Recommendation | 15 evidence-based cards (5 field verification, 5 geochemical sampling, 5 desk review) | SUCCESS |

Decision Engine: agreement with Agent 5 Spearman 1.0; Monte-Carlo shows the top five are interchangeable within
uncertainty (each has rank intervals reaching 1); weight sensitivity minimum Spearman 0.99.

Synthetic validation (Generative AI): 17/17 acceptance criteria, 0 schema violations, median KS 0.046,
0 exact copies, DCR ratio 1.02; three columns (tonnage, production, demand) differ detectably (KS p < 0.05).

Tests: Main environment, full suite: **339 passed, 38 skipped (SDV-dependent), 0 failed**. Stage 2 venv (`mn-stage2`): **123 passed, 1 failed** — the known `zone_conditional` boundary-mass test (2.2 % vs strict 2 %, non-default comparison strategy; threshold not relaxed).

Reports: `reports/REAL_DATA_DEMONSTRATION_REPORT.md`, `reports/BHARVELI_TARGET_ANALYSIS_REPORT.md`,
`reports/SYNTHETIC_DATA_VALIDATION_REPORT.md`. Viva material: `VIVA_PREPARATION/`.
