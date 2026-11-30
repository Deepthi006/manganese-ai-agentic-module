# Project Overview

**Project title:** Multimodal AI-Based Manganese Exploration, Resource Estimation and Supply Risk Assessment
**Programme:** B.Tech Computer Science — Capstone Project
**Module documented here:** Agentic AI and Generative AI
**Document status:** Stage 7 final documentation (prepared 29 November 2026)

> **Data disclaimer.** Every result in this project is produced from an artificially generated
> (SIMULATED) dataset. No figure in this documentation is a real geological observation, a real
> mineral discovery, a JORC-compliant resource estimate, or a real market forecast. The system is
> decision support only and never authorises drilling or any field activity.

---

## 1. Introduction

Manganese is an essential input for steel production and an increasingly important material for
battery technologies. Deciding where to explore for manganese involves combining many kinds of
evidence: geological setting, geochemical grade, geophysical signals, estimated tonnage, the
uncertainty of those estimates, and the balance between expected production and demand.

This capstone project builds an AI-based decision-support platform for that problem. The work is
divided into five modules. This repository contains the **Agentic AI and Generative AI module**,
which coordinates specialist software agents, ranks exploration targets transparently, and presents
the results in an interactive dashboard with a mandatory human review step.

## 2. Problem statement

Exploration decisions are often made from evidence that is scattered across separate datasets and
expert reports. This makes it hard to:

- compare many candidate locations consistently;
- see *why* a location is ranked highly;
- understand how uncertain the resource estimates are;
- consider supply risk (demand versus predicted production) alongside geology; and
- keep a clear human-in-the-loop record before any field decision.

The module addresses these problems with a pipeline of specialist agents, a transparent
multi-criteria Decision Engine, and a dashboard — while making it impossible for the software to
authorise drilling on its own.

## 3. Objectives

| # | Objective | Status |
|---|---|---|
| 1 | Create a reproducible simulated manganese exploration dataset with documented schema | Implemented (Stage 1) |
| 2 | Generate synthetic tabular data with SDV and evaluate its quality | Implemented; output verified against the simulated seed (Stage 2, `zone_hierarchical` GaussianCopula). Optional CTGAN comparison postponed (not run) |
| 3 | Implement six specialist agents with transparent, rule-based logic | Implemented (Stage 3) |
| 4 | Orchestrate the agents with dependency ordering, parallelism, failure handling and an audit log | Implemented (Stage 4) |
| 5 | Build a transparent Decision Engine: ranking, score breakdowns, uncertainty, risk, sensitivity, recommendations | Implemented (Stage 5) |
| 6 | Provide an interactive Streamlit dashboard with persistent human review | Implemented (Stage 6) |
| 7 | Final testing, integration verification and documentation | Implemented (Stage 7, this document set) |

## 4. The five project modules

The project defines five modules. The four partner modules are described in
`schemas/integration_schema.json`, which also specifies how their outputs map onto this module's
internal schema.

| Module | Scope (as defined in the integration schema) | Status in this repository |
|---|---|---|
| 1. Remote Sensing | Satellite / drone spectral and structural features (e.g. `spectral_mn_index`, `ndvi`, lineament density) | Outputs **not available**; mapping defined only |
| 2. Geochemistry | Soil / rock assays (`mn_ppm`, `fe_ppm`, `co_ppm`, `ni_ppm`) | Outputs **not available**; mapping defined only |
| 3. Geophysics | Magnetic and gravity surveys (`total_magnetic_intensity_nT`, `bouguer_anomaly_mGal`, depth estimates) | Outputs **not available**; mapping defined only |
| 4. Socio-economic / market | Demand, logistics, regulatory risk, price | Outputs **not available**; mapping defined only |
| 5. **Agentic AI and Generative AI** (this module) | Simulated + synthetic data, specialist agents, orchestration, Decision Engine, dashboard | **Implemented** (Stage 2 verified against the simulated seed; CTGAN comparison postponed (not run)) |

Because partner outputs were not available, this module uses a simulated dataset whose columns
stand in for the evidence each partner module would provide (for example, `magnetic_intensity_nT`
stands in for geophysics and `expected_demand_kt_yr` for the socio-economic module).

## 5. The Agentic AI and Generative AI module

### 5.1 Generative AI (Stage 1 and Stage 2)

- **Stage 1 — Simulated dataset (implemented).** `data_generation/simulate_dataset.py` generates
  500 exploration records across five Indian manganese-bearing zones (Bastar Craton, Eastern Ghats
  Belt, Dhalbhum Formation, Chindwara Belt, Vizag Shelf) with a fixed random seed (42). The dataset
  has 19 columns, including coordinates, rock type, exploration stage, Mn and Fe grade, magnetic
  intensity, prospectivity, tonnage, uncertainty, predicted production and expected demand. Every
  record is labelled `data_source = SIMULATED`.
- **Stage 2 — Synthetic data generation (implemented; verified against the simulated seed).**
  `generative_ai/` generates 500 synthetic records (labelled `data_source = SYNTHETIC`,
  IDs `SYN-LOC-0001…0500`) with SDV 1.11.0 in a separate virtual environment. Three
  GaussianCopula strategies are selectable; the default, **`zone_hierarchical`**, fits one
  GaussianCopula per geological zone on pooled, data-driven transforms (grade clusters, rock-type
  effects and spread, cluster effect on prospectivity) and samples exact zone and cluster quotas
  with range-rejection instead of clamping. It is the only strategy that meets all 17 approved
  acceptance criteria (for example zone-ranking Spearman 1.0, boundary mass 1.6 % ≤ 2 %, SDV
  quality score 92.7 %) and its output is byte-reproducible. "Verified" means fidelity to the
  SIMULATED seed only — not validation against real geological data. The optional CTGAN
  comparison has not been run.

### 5.2 Agentic AI (Stages 3–6)

- **Six specialist agents** (`agents/`), each a subclass of a common `BaseAgent` returning a
  standard `AgentResult` (status, outputs, errors, timing):
  Data Validation (critical), Geological Analysis, Resource Assessment, Production Risk Assessment,
  Exploration Decision, and Recommendation & Explanation. All logic is deterministic Python — no
  language model is called.
- **Orchestrator** (`engine/orchestrator.py`) — runs validation first (and halts the pipeline if it
  fails), runs three analysis agents in parallel, then the decision and recommendation agents, and
  assembles a structured JSON report with an audit log.
- **Decision Engine** (`decision_engine/`) — consumes the orchestrator's real agent outputs and
  produces ranked targets with two separate scores (geological prospectivity and strategic
  priority), full score breakdowns, resource-uncertainty ranges, an independent production-risk
  report, evidence-based recommendations and a sensitivity analysis. Weights are labelled
  *initial experimental weights*.
- **Dashboard** (`app.py`, `dashboard/`) — a Streamlit application, *MANGANESE EXPLORATION
  INTELLIGENCE SYSTEM*, with ten sections, live orchestration, downloads and a persistent human
  review workflow.

### 5.3 Safety principles built into the module

1. Human geological review is mandatory for every target and every recommendation.
2. `drilling_authorised` is always `false`; the review database rejects any other value.
3. Simulated and synthetic data are labelled throughout; resource categories are explicitly
   *not* JORC-compliant.
4. Scoring is transparent: every score can be decomposed into its weighted components.

## 6. System architecture (summary)

```
Simulated dataset (CSV, 500 × 19)
        │
        ▼
Stage 4 Orchestrator ──► 1. Data Validation Agent (critical — halts on failure)
                         2. Geological │ Resource │ Production Risk agents (parallel threads)
                         3. Exploration Decision Agent
                         4. Recommendation & Explanation Agent
        │  structured JSON report + audit log  (outputs/reports/)
        ▼
Stage 5 Decision Engine ──► ranked targets, score breakdowns, uncertainty, risk report,
                            recommendations, sensitivity   (outputs/decision_engine/)
        │
        ▼
Stage 6 Streamlit dashboard ──► 10 sections, downloads, human review (SQLite)
```

See `SYSTEM_ARCHITECTURE.md` for the complete description.

## 7. Technology stack

Versions below are those installed in the environment where Stage 7 verification was run.

| Layer | Technology | Verified version |
|---|---|---|
| Language | Python | 3.11.9 |
| Data handling | pandas, NumPy | 2.3.3, 2.3.3 |
| Scientific | SciPy, scikit-learn | 1.16.2, 1.7.2 (not required by agents or engine) |
| Visualisation | Plotly (dashboard), Matplotlib + Seaborn (Stage 2 plots) | 6.3.0, 3.10.8, 0.13.2 |
| Dashboard | Streamlit | 1.50.0 |
| Persistence | JSON / CSV files, SQLite (standard library) | — |
| Testing | pytest, Streamlit AppTest | 9.2.0 |
| Synthetic data | SDV, CTGAN, PyTorch (CPU) — separate venv `mn-stage2` with NumPy 1.26.4 / pandas 2.2.2 | 1.11.0, 0.9.1, 2.2.2 (CTGAN installed, comparison not run) |
| LLM | None — no paid API is used; `anthropic` is listed as optional in `requirements.txt` but is not imported anywhere | — |

## Upgrade (30 November 2026): real Bharveli data in the agent pipeline

The six agents now run in two explicit modes: **SIMULATED/SYNTHETIC** (original tabular code, unchanged) and
**REAL_BHARVELI** (additive `_run_real()` methods). In real mode they process the 15 real team targets from
`incoming_team_data/processed/vectors/prospectivity_targets.geojson` through a validated, read-only adapter
(`integration/bharveli_adapter.py`), coordinated by the existing orchestrator (`mode="REAL_BHARVELI"`) and a
transparent real-mode Decision Engine (`decision_engine/real_mode.py`). No grade, tonnage, reserve or production
value is invented: the Resource and Production Risk agents report this evidence as unavailable (status PARTIAL).

| Data mode | Label in the dashboard | Source | Grade / tonnage / production? |
|---|---|---|---|
| REAL_BHARVELI | REAL BHARVELI DATA (teal) | team satellite prospectivity model, 15 targets | **No** — reported as unavailable |
| SIMULATED | SIMULATED DATA (amber) | Stage 1 generator, 500 rows | yes (simulated) |
| SYNTHETIC | SYNTHETIC (GENERATED) DATA (blue) | Stage 2 zone_hierarchical GaussianCopula | yes (generated) |

Main real-data result: TGT_001 ranks first (composite 0.9479; Monte-Carlo rank 1–5), recommended action
*field verification and mapping*; all 15 targets remain PENDING_HUMAN_REVIEW and no drilling is authorised.
