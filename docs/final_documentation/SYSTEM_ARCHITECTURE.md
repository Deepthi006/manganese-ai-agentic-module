# System Architecture

This document describes the implemented architecture of the Agentic AI and Generative AI module.
All names refer to real files and functions in the repository.

---

## 1. Layered architecture

```mermaid
flowchart TD
    subgraph DATA["Data layer"]
        D1["data/simulated/manganese_simulated_dataset.csv<br/>500 rows × 19 cols, SIMULATED"]
        D2["data/synthetic/ (Stage 2 — 500 SYNTHETIC rows, zone_hierarchical)"]
        D3["CSV / JSON upload (dashboard)"]
    end
    subgraph AGENTS["Stage 3 — specialist agents (agents/)"]
        A1["1 Data Validation Agent (critical)"]
        A2["2 Geological Analysis Agent"]
        A3["3 Resource Assessment Agent"]
        A4["4 Production Risk Assessment Agent"]
        A5["5 Exploration Decision Agent"]
        A6["6 Recommendation & Explanation Agent"]
    end
    subgraph ORCH["Stage 4 — engine/orchestrator.py"]
        O["ManganeseOrchestrator.run()"]
    end
    subgraph DE["Stage 5 — decision_engine/"]
        E["DecisionEngine.run()"]
    end
    subgraph UI["Stage 6 — app.py + dashboard/"]
        S["services/ (no Streamlit)"] --> V["views/ (10 sections)"]
        R[("SQLite review DB")]
    end
    D1 --> O
    D3 --> O
    O --> A1 --> A2 & A3 & A4 --> A5 --> A6
    O -->|"pipeline_result JSON<br/>outputs/reports/"| E
    E -->|"decision report JSON + CSV<br/>outputs/decision_engine/"| S
    O --> S
    V --> R
```

| Layer | Package | Responsibility |
|---|---|---|
| Data | `data/`, `data_generation/`, `generative_ai/` | Simulated dataset (Stage 1); synthetic generator (Stage 2, verified against the simulated seed — see §4b) |
| Agents | `agents/` | Six deterministic specialist agents sharing `BaseAgent` / `AgentResult` |
| Orchestration | `engine/orchestrator.py` | Execution order, parallelism, failure handling, audit log, report assembly |
| Decision | `decision_engine/` | Multi-criteria scoring, uncertainty, risk report, recommendations, sensitivity |
| Presentation | `app.py`, `dashboard/` | Streamlit UI, downloads, human review persistence |
| Contracts | `schemas/` | Input schema and partner-module integration schema |

Placeholder packages `orchestrator/` and `generative/` contain only an `__init__.py`; the working
code is in `engine/` and `generative_ai/` respectively.

## 2. The six agents

Every agent extends `agents.base_agent.BaseAgent`. The public `run(inputs)` method wraps the
agent-specific `_run()` with timing and exception handling and returns an `AgentResult`:

```text
AgentResult: agent_name, status (SUCCESS | PARTIAL | FAILED | SKIPPED), outputs (dict),
             errors (list), warnings (list), timestamp (ISO-8601 UTC), duration_s, input_summary
```

A **critical** agent re-raises its error so that the orchestrator halts. Only the Data Validation
Agent is critical. No agent calls a language model.

| # | Agent (file) | Responsibility | Key rules / constants | Main outputs |
|---|---|---|---|---|
| 1 | Data Validation (`data_validation_agent.py`) — **critical** | Schema, types, missing values, duplicates, value ranges, category validity, logic rules, quality score | 16 required columns; minimum 10 rows; ranges e.g. Mn 0–65 %, lat 8–36; quality < 50 % halts | `is_valid`, `quality_score`, `range_violations`, `category_violations`, `logic_violations`, `validation_warnings` |
| 2 | Geological Analysis (`geological_analysis_agent.py`) | Per-zone statistics, zone ranking, rock-type summary, anomaly detection, grade bands | Zone score = 40 % mean grade/60 + 30 % mean prospectivity/100 + 20 % high-grade share + 10 % magnetic/700; high grade ≥ 35 % Mn; anomaly: Mn > 60 %, Fe > 50 % with Mn > 40 %, prospectivity > 95 | `zone_statistics`, `zone_ranking`, `rock_type_summary`, `anomalous_records`, `grade_distribution`, `overall_geological_summary` |
| 3 | Resource Assessment (`resource_assessment_agent.py`) | Contained Mn, confidence-adjusted tonnage, simulated JORC-style categories, economic flag | contained Mn = tonnage × grade/100; Measured < 20 %, Indicated 20–45 %, Inferred ≥ 45 % uncertainty; economic: grade ≥ 35 %, tonnage > 0.1 Mt, uncertainty < 60 % | `location_assessments`, `portfolio_summary`, `resource_category_counts`, `top_locations`, `economic_prospects`, `total_contained_mn_Mt` |
| 4 | Production Risk Assessment (`production_risk_agent.py`) | Supply gap and composite risk score per location | gap = max(demand − production, 0); CRITICAL > 500, HIGH > 200, MEDIUM > 50 kt/yr; risk score = 100 × (0.40 gap/max-demand + 0.30 uncertainty/100 + 0.30 stage risk) | `location_risks`, `risk_summary`, `risk_level_counts`, `critical_risk_locs`, `high_risk_locs`, `supply_risk_flag_analysis` |
| 5 | Exploration Decision (`exploration_decision_agent.py`) | Stage 4 composite ranking and tiers | 0.40 prospectivity + 0.35 resource + 0.25 (1 − risk/100), normalised by dataset maxima; PRIORITY ≥ 65, PROMISING ≥ 40 | `ranked_locations`, `tier1_locations`, `tier2_locations`, `top_10`, `decision_summary`, `safety_note` |
| 6 | Recommendation & Explanation (`recommendation_agent.py`) | Template-based text: executive summary, location cards, portfolio actions, alerts, caveats | Deterministic string templates | `executive_summary`, `top_location_recommendations`, `portfolio_recommendations`, `risk_alerts`, `data_quality_notes`, `limitations_and_caveats` |

## 3. Agent orchestration workflow (Stage 4)

`ManganeseOrchestrator(dataset_path=None, dataframe=None, max_workers=3, run_id=None).run()`:

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant V as Data Validation
    participant G as Geological
    participant R as Resource
    participant P as Production Risk
    participant D as Exploration Decision
    participant C as Recommendation
    O->>O: load CSV or in-memory DataFrame
    O->>V: STEP 1 (critical)
    alt validation fails
        V-->>O: ValidationError → status FAILED, pipeline halts
    end
    par STEP 2 (ThreadPoolExecutor)
        O->>G: dataset
        O->>R: dataset
        O->>P: dataset
    end
    O->>D: STEP 3 — dataset + geological/resource/risk/validation outputs
    O->>C: STEP 4 — dataset + all previous outputs
    O->>O: assemble final_report, audit_log, overall status
```

- A non-critical agent that fails is recorded as `FAILED`; downstream agents receive an empty dict
  for its outputs and the overall status becomes `PARTIAL`.
- `save_report(result, run_id)` writes `outputs/reports/orchestration_report_<run_id>.json`.

**Orchestration result (top level):** `run_id`, `status` (SUCCESS | PARTIAL | FAILED | ERROR),
`started_at`, `completed_at`, `duration_s`, `pipeline_steps` (six full `AgentResult` dicts keyed
`step1_validation`, `step2_geological`, `step2_resource`, `step2_risk`, `step3_decision`,
`step4_recommendation`), `audit_log` (one summary entry per agent), `final_report` (seven
sections: `report_metadata`, `data_validation`, `geological_analysis`, `resource_assessment`,
`production_risk`, `exploration_decisions`, `recommendations`), `error`.

## 4. Decision Engine workflow (Stage 5)

```mermaid
flowchart LR
    I["inputs.build_inputs()<br/>check Stage 4 status, required steps,<br/>join agent records with dataset,<br/>cross-check grades"] --> S["scoring.score_locations()"]
    S --> U["uncertainty.assess_uncertainty()"]
    S --> K["risk_report.build_risk_report()"]
    S --> N["sensitivity: weight ±20 %,<br/>supply interpretation, Stage 4 comparison"]
    U & K & N --> M["recommendations.build_recommendations()"]
    M --> J["DecisionEngine.run() → report dict<br/>save_report() → JSON + CSV"]
```

### 4.1 Inputs

The engine reads the **actual agent outputs** from a Stage 4 `pipeline_result` (live or loaded
from a saved JSON) and only two dataset columns that no agent outputs (`prospectivity_score`,
`rock_type`). It refuses to run if the Stage 4 status is not SUCCESS/PARTIAL, if a required step
failed or is missing, if required fields are absent, or if the dataset grades do not match the
Resource Assessment Agent's records (i.e. the report came from a different dataset).

### 4.2 Two separate scores

| Score | Definition | Uses production risk? |
|---|---|---|
| `geological_prospectivity_score` (0–100) | 100 × (0.60 · prospectivity/100 + 0.25 · zone geological score/100 + 0.15 · rock potential) | **No** |
| `strategic_priority_score` (0–100) | 100 × Σ weight × criterion (table below) | Yes, via the fourth criterion |

| Criterion | Weight* | Normalised value (0–1) |
|---|---|---|
| Geological potential | 0.30 | geological prospectivity / 100 |
| Resource quality | 0.30 | 0.60 · clip((grade − 10)/36) + 0.40 · log1p(contained Mn)/log1p(25) |
| Resource confidence | 0.15 | 0.50 · (1 − uncertainty/100) + 0.50 · stage confidence factor |
| Production / supply risk | 0.25 | 0.40 · supply-shortage term + 0.60 · (1 − operational/data risk) |

\* *Initial experimental weights — not scientifically validated.* All bounds are **fixed** (not
dataset-relative), so a location's score does not depend on which other rows are in the run.

### 4.3 Production-risk decomposition

The Production Risk Agent's `risk_score` blends two different things. Using the agent's own
constants, the engine splits it:

```text
operational_data_risk_points = 100 × (0.30 × uncertainty/100 + 0.30 × stage_risk)
supply_shortage_points       = risk_score − operational_data_risk_points   (the 0.40 · gap part)
```

Operational/data risk always lowers strategic priority. The effect of supply shortage is
configurable: `increase` (default — a shortage raises strategic value), `decrease` (reproduces the
Stage 4 behaviour exactly) or `neutral`.

### 4.4 Tiers, gating and human review

- Tiers: PRIORITY ≥ 65, PROMISING ≥ 40, otherwise LOW_PRIORITY.
- Gating → `REVIEW_REQUIRED`: anomalous record; Inferred resource with uncertainty > 60 % that
  would otherwise be PRIORITY; or any missing evidence (a missing component is excluded and the
  remaining sub-weights re-normalised — evidence is never invented).
- Every target and recommendation carries `human_review_required: true` and
  `drilling_authorised: false`.

### 4.5 Decision report (output)

`report_metadata`, `configuration` (all weights + `weights_status` label), `human_review`,
`summary`, `ranked_targets` (per target: scores, tiers, `score_breakdown`, `production_risk`,
`evidence`, gating reasons, review flags), `resource_uncertainty` (low/base/high ranges),
`production_risk_report` (by zone, by stage, decomposition, interpretation), `recommendations`
(target cards, portfolio recommendations, review items), `sensitivity_analysis`,
`stage4_comparison`. Saved as `outputs/decision_engine/decision_report_<run_id>_<scenario>.json`
plus `ranked_targets_<run_id>_<scenario>.csv` (26 columns).

Scenario presets in `decision_engine/config.py`: `baseline`, `geology_focus`, `risk_averse`,
`stage4_equivalent_risk`.

## 4b. Synthetic data generator (Stage 2)

Runs in a separate virtual environment (`mn-stage2`: SDV 1.11.0, NumPy 1.26.4, pandas 2.2.2,
PyTorch 2.2.2 CPU) because SDV 1.11.0 requires NumPy < 2. Downstream stages only read its CSV.

| File | Role |
|---|---|
| `generative_ai/synthetic_generator.py` | Pre-processing (drops ID/metadata columns, removes SDV's auto-detected primary key), strategy registry `STRATEGIES`, `generate_synthetic_dataset(strategy=...)`, post-processing (deterministic category fallback, `supply_risk_flag` re-derivation, `SYN-LOC-XXXX` IDs, `data_source = SYNTHETIC`), model save/load |
| `generative_ai/zone_conditional.py` | `ZoneConditionalSynthesizer` and `ZoneHierarchicalSynthesizer` |
| `generative_ai/quality_evaluation.py` | SDV quality report, statistics, correlations, plots, `compare_zone_statistics()`, `compare_rock_statistics()` |
| `generative_ai/data_generator.py` | CLI runner: `--strategy {zone_hierarchical (default), zone_conditional, single}`, `--n-records`, optional `--ctgan` |

**Default strategy `zone_hierarchical`** (two levels, all rules data-driven):

1. *Level 1 — pooled over all 500 rows:* Mn-grade clusters from the largest gap in sorted grades
   (18.39 → 26.84 %, used only if the gap is ≥ 2 pp and ≥ 5× the next gap); partially pooled
   rock-type means for columns that depend on rock type (Kruskal p < 0.01 and η² ≥ 0.05 →
   magnetic intensity, prospectivity); rock-specific SD where spreads differ (Levene p < 0.01 →
   magnetic intensity); pooled cluster means for columns with a cluster step effect (same rule →
   prospectivity).
2. *Level 2 — one SDV GaussianCopula per geological zone* on the transformed columns (grade →
   cluster + offset; adjusted columns → residuals; normal marginals for transformed columns because
   SDV's free-loc/scale Beta fit can collapse).
3. *Sampling:* exact zone quotas (largest remainder) and exact per-zone cluster quotas (rows of each
   cluster kept from unconditional draws = exact conditional sampling); rows outside each zone's
   observed ranges (and the zone's cluster grade range) are rejected, never clamped; inverse
   transforms; rows shuffled with seed 42. RDT and SDV seed themselves deterministically, so output
   is byte-reproducible; the fitted model is saved before sampling (`synthesizer_model.pkl`).

Outputs: `data/synthetic/manganese_synthetic_dataset.csv` (500 × 19, Stage 1 schema),
`synthetic_metadata.json` (strategy, quotas, acceptance rates, level-1 estimates),
`synthesizer_model.pkl`, and `outputs/stage2_plots/` (plots, statistics, quality report JSON with
zone and rock statistics). `single` (one copula) and `zone_conditional` (one copula per zone) remain
selectable for comparison.

## 5. Dashboard integration (Stage 6)

```text
app.py                      page config, theme CSS, st.navigation (5 groups, 10 pages), sidebar status
dashboard/services/         adapters over existing modules — no Streamlit imports, unit-tested
  data_service.py           load default dataset, parse CSV/JSON uploads, profile, validate (DataValidationAgent)
  analysis_service.py       run ManganeseOrchestrator in a worker thread + DecisionEngine; progress from
                            orchestrator log messages; process-wide lock prevents duplicate runs;
                            load latest saved Stage 4/5 reports
  report_service.py         agent status, audit log, ranked/uncertainty tables, downloads, Markdown summary
  review_service.py         SQLite review store (append-only history; CHECK drilling_authorised = 0)
  generative_status.py      Stage 2 inspection via ast + importlib.util.find_spec (no import side effects);
                            evaluates the 17 acceptance criteria from the saved quality report and shows
                            VERIFIED_AGAINST_SIMULATED_SEED only if all pass (else a non-verified status)
dashboard/components/       theme.py (palette, CSS, badges), charts.py (Plotly builders), widgets.py
dashboard/views/            overview, dataset, generative, geological, resource, risk,
                            control_centre, decision, recommendations, human_review
.streamlit/config.toml      dark theme (charcoal/navy, orange primary)
```

**Start-up behaviour:** the dashboard loads the most recent saved Stage 4 report in
`outputs/reports/` (files named `orchestration_report_TEST*` are excluded) and its matching
baseline decision report. If no decision report matches, the existing `DecisionEngine` is run on
the saved Stage 4 result in memory. If no usable report exists, analysis pages show guidance to
use **Run Analysis**.

**Human review:** options `PENDING_HUMAN_REVIEW`, `APPROVE`, `NEEDS_MORE_EVIDENCE`, `REJECT`.
Nothing is stored until a reviewer explicitly submits a decision with their name (a comment is
required for NEEDS_MORE_EVIDENCE and REJECT). Database: `outputs/human_review/review_decisions.db`
(override with the `MANGANESE_REVIEW_DB` environment variable).

## 6. Input formats

**Dataset (CSV or JSON).** Standard contract: `schemas/input_schema.json`. The Data Validation
Agent requires these 16 columns:

`location_id, geological_zone, latitude, longitude, rock_type, exploration_stage, depth_to_ore_m,
iron_content_pct, manganese_grade_pct, magnetic_intensity_nT, prospectivity_score,
estimated_tonnage_Mt, resource_uncertainty_pct, predicted_production_kt_yr,
expected_demand_kt_yr, supply_risk_flag`

The simulated file adds `data_source`, `generated_at`, `simulation_seed` (19 columns in total).
Valid categories: 5 geological zones, 7 rock types, 5 exploration stages. JSON uploads may be a
list of records, `{"records": [...]}` (or `data`/`rows`), or a column mapping `{column: [values]}`.

**Units:** grade and iron in % by weight; tonnage in million tonnes (Mt); production and demand in
kilotonnes per year (kt/yr); depth in metres; magnetic intensity in nanotesla (nT).

## 7. Output formats

| Output | Location | Format |
|---|---|---|
| Orchestration report | `outputs/reports/orchestration_report_<run_id>.json` | JSON (section 3) |
| Decision report | `outputs/decision_engine/decision_report_<run_id>_<scenario>.json` | JSON (section 4.5) |
| Ranked targets | `outputs/decision_engine/ranked_targets_<run_id>_<scenario>.csv` | CSV, 26 columns |
| Human review decisions | `outputs/human_review/review_decisions.db` | SQLite table `review_decisions` |
| Dashboard downloads | browser | ranked CSV, decision JSON, orchestration JSON, Markdown summary, review CSV, processed dataset CSV |

## 8. Data-flow explanation

1. The simulated CSV (or an uploaded CSV/JSON) is loaded as a pandas DataFrame.
2. The **Data Validation Agent** checks it. If it fails, the orchestrator stops and reports `FAILED`.
3. The **Geological**, **Resource** and **Production Risk** agents each receive the same DataFrame
   and run in parallel threads.
4. The **Exploration Decision Agent** receives the DataFrame plus the three analysis outputs and the
   validation output, and produces the Stage 4 ranking.
5. The **Recommendation Agent** receives everything above and writes structured text.
6. The **orchestrator** packages all six `AgentResult`s, an audit log and a seven-section final
   report into one JSON-serialisable dict.
7. The **Decision Engine** reads that dict, joins per-location agent records on `location_id`,
   computes the two scores, uncertainty ranges, risk decomposition, recommendations and
   sensitivity, and returns a decision report.
8. The **dashboard** displays both reports, lets a user re-run the pipeline or re-score with another
   scenario, offers downloads, and records explicit human review decisions. No step authorises drilling.

## Upgrade (30 November 2026): dual-mode architecture

The six agents now run in two explicit modes: **SIMULATED/SYNTHETIC** (original tabular code, unchanged) and
**REAL_BHARVELI** (additive `_run_real()` methods). In real mode they process the 15 real team targets from
`incoming_team_data/processed/vectors/prospectivity_targets.geojson` through a validated, read-only adapter
(`integration/bharveli_adapter.py`), coordinated by the existing orchestrator (`mode="REAL_BHARVELI"`) and a
transparent real-mode Decision Engine (`decision_engine/real_mode.py`). No grade, tonnage, reserve or production
value is invented: the Resource and Production Risk agents report this evidence as unavailable (status PARTIAL).

```mermaid
flowchart LR
  G[(Team GeoJSON<br/>15 real targets)] --> A[Bharveli adapter<br/>validation + provenance]
  S[(Simulated CSV)] --> O
  Y[(Synthetic CSV)] --> O
  A --> O[Orchestrator<br/>mode = REAL_BHARVELI / SIMULATED / SYNTHETIC]
  O --> V[1 Data Validation<br/>critical]
  V --> GE[2 Geological] & RE[3 Resource] & PR[4 Production Risk]
  GE & RE & PR --> DE5[5 Exploration Decision]
  DE5 --> R6[6 Recommendation]
  R6 --> E{Decision Engine<br/>Stage 5 or real mode}
  E --> H[Human Review<br/>mandatory · drilling never authorised]
  E --> UI[Streamlit dashboard · 16 pages]
```

**Mode dispatch.** `BaseAgent.run()` calls `_dispatch()`: no `data_mode` / SIMULATED / SYNTHETIC → the original
`_run()`; REAL_BHARVELI → the agent's `_run_real()`. Agents may return `agent_status = PARTIAL` with
`agent_warnings` (additive contract) when evidence is unavailable.

**Orchestrator additions** (`engine/orchestrator.py`, v2.0.0): `mode`, `team_data_dir`, `max_retries` (1 retry for
non-critical agents after an *unexpected* error; deliberate dependency failures are not retried), declared
`STEP_DEPENDENCIES` with `dependencies_met` per step, `execution_context` (versions, order, Python),
`provenance` (source SHA-256), real reports saved to `outputs/real_bharveli/` (never mixed with simulated
reports), and the fixed `source` label.

**Real-mode Decision Engine** (`decision_engine/real_mode.py`): composite = Σ weight × criterion over
prospectivity (0.35), geologic setting (0.20), surface analogue (0.20), certainty = 1 − uncertainty (0.10),
brownfield proximity (0.10), evidence completeness (0.05); weights re-normalised over available criteria;
2,000-draw seeded Monte-Carlo rank stability; ±20 % weight sensitivity; tiers by median rank; every target
`review_required`, `drilling_authorised = False`, `reserve_status = NOT_A_RESERVE`.

Full diagrams: `diagrams/ARCHITECTURE_AND_WORKFLOW_DIAGRAMS.md`.
