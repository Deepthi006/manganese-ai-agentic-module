# Multimodal AI-Based Manganese Exploration, Resource Estimation and Supply Risk Assessment

> **B.Tech Computer Science Capstone Project — Module: Agentic AI & Generative AI**

---

## Project Overview

This project implements an AI-driven platform for manganese mineral exploration decision-making.
It uses a multi-agent architecture powered by Python, Streamlit, and optionally the Anthropic Claude API.

**Key capabilities:**
- Synthetic geological data generation (SDV/CTGAN)
- Specialised AI agents for geological analysis, resource assessment and risk evaluation
- Transparent, reproducible ranking and risk-scoring engine
- Interactive Streamlit dashboard with downloadable reports
- Integration-ready schemas for real data from partner modules

---

## Folder Structure

```
Manganese_AI_Capstone/
├── data/
│   ├── simulated/          # Seed dataset (clearly labelled as simulated)
│   └── synthetic/          # CTGAN-generated records
├── agents/
│   ├── __init__.py
│   ├── data_validation_agent.py
│   ├── geological_analysis_agent.py
│   ├── resource_assessment_agent.py
│   ├── production_risk_agent.py
│   ├── exploration_decision_agent.py
│   └── recommendation_agent.py
├── orchestrator/
│   ├── __init__.py
│   └── agent_orchestrator.py
├── generative/
│   ├── __init__.py
│   └── synthetic_data_pipeline.py
├── decision_engine/
│   ├── __init__.py
│   └── ranking_engine.py
├── dashboard/
│   └── app.py
├── schemas/
│   ├── input_schema.json
│   └── integration_schema.json
├── docs/
│   ├── architecture_diagram.md
│   └── workflow_diagram.md
├── tests/
│   ├── test_stage1_data.py
│   ├── test_stage2_synthetic.py
│   └── test_stage3_agents.py
├── reports/                # Auto-generated reports saved here
├── data_generation/
│   ├── __init__.py
│   └── simulate_dataset.py
├── requirements.txt
└── README.md
```

---

## Stages

| Stage | Description | Status |
|-------|-------------|--------|
| 1 | Simulated geological dataset | ✅ Done |
| 2 | Synthetic data generation (SDV) | ✅ Done — `zone_hierarchical` output verified against the simulated seed (CTGAN comparison not run) |
| 3 | Individual AI agents | ✅ Done |
| 4 | Agent orchestration | ✅ Done |
| 5 | Decision engine | ✅ Done |
| 6 | Streamlit dashboard | ✅ Done |
| 7 | Testing & documentation | ⬜ |

---

## Setup

```bash
pip install -r requirements.txt
python data_generation/simulate_dataset.py
streamlit run app.py
```

SDV / CTGAN are **not** required for the dashboard. Stage 2 generation runs in a separate
environment (SDV 1.11.0 needs NumPy < 2) — see `docs/final_documentation/INSTALLATION_AND_EXECUTION.md`.

---

## Stage 6 — Streamlit Dashboard (MANGANESE EXPLORATION INTELLIGENCE SYSTEM)

Launch from the project root:

```bash
streamlit run app.py
```

Then open http://localhost:8501. On start-up the dashboard loads the latest saved Stage 4 report
(`outputs/reports/`, test reports excluded) and its matching Stage 5 decision report
(`outputs/decision_engine/`). If none exist, open **Agentic AI Control Centre → Run Analysis**.

| Section | What it shows | Source |
|---|---|---|
| Overview | KPIs (locations, mean grade, mean prospectivity, tonnage in Mt, priority count, pending reviews, validation), shortage/surplus, map, tier/risk/zone charts | Dataset, Stage 4 agents, Stage 5 |
| Dataset Management | Default SIMULATED dataset or CSV/JSON upload, preview, dtypes, missing/duplicates, validation, processed-data download | Data Validation Agent |
| Generative AI | Stage 2 module inspection, dependency status, and the 17 acceptance criteria evaluated from the saved quality report — `VERIFIED_AGAINST_SIMULATED_SEED` only when all pass | `generative_ai/` (read only), `outputs/stage2_plots/` |
| Geological Analysis | Formations, indicators, prospectivity, rock types, anomalies, filters, map | Geological Analysis Agent |
| Resource Assessment | Grade, tonnage, contained Mn, categories, confidence, low/base/high ranges | Resource Assessment Agent + Stage 5 uncertainty |
| Production Risk | Production vs demand, gap, shortage/surplus, risk levels, zone/stage comparison, risk interpretation | Production Risk Agent + Stage 5 risk report |
| Agentic AI Control Centre | **Run Analysis** (existing orchestrator + Decision Engine), live progress, six agent statuses, outputs, audit log; duplicate runs blocked | `engine/orchestrator.py`, `decision_engine/` |
| Decision Engine | Ranked targets, strategic vs geological scores, breakdowns, reasons, uncertainty, risk, sensitivity, scenario re-scoring, filters | Stage 5 `DecisionEngine` |
| Recommendations & Reports | Target and portfolio recommendations with evidence, missing evidence, warnings, review status, CSV/JSON/Markdown downloads | Stage 5 report, Stage 4 report |
| Human Review | PENDING_HUMAN_REVIEW / APPROVE / NEEDS_MORE_EVIDENCE / REJECT per target, persisted to SQLite | `outputs/human_review/review_decisions.db` |

**Human review rules:** a decision is stored only when a reviewer explicitly submits one (name required;
comment required for NEEDS_MORE_EVIDENCE and REJECT). APPROVE means approved for investigation *planning*
only. `drilling_authorised` is always false — the database rejects any other value.
Set `MANGANESE_REVIEW_DB` to use a different database file.

Code layout: `app.py` (entry + navigation) · `dashboard/services/` (business-logic adapters, no Streamlit) ·
`dashboard/components/` (theme, Plotly charts, widgets) · `dashboard/views/` (one module per section) ·
`.streamlit/config.toml` (dark theme). Tests: `python -m pytest tests/test_stage6_dashboard.py -v`.

---

## ⚠️ Data Disclaimer

All records in `data/simulated/` and `data/synthetic/` are **artificially generated** for
demonstration and research purposes only. They do not represent real geological surveys,
mining claims, or verified mineral deposits.

---

## Integration Readiness

Partner module outputs can be dropped into `data/` as CSV or JSON following the schemas
defined in `schemas/input_schema.json` and `schemas/integration_schema.json`.
The pipeline will automatically detect and use real data where available.

## Upgrade (30 November 2026): REAL Bharveli mode

- Six agents run on the **real** Bharveli targets (`mode="REAL_BHARVELI"`) as well as on simulated/synthetic data.
- Run: `python run_real_bharveli.py` · dashboard: `python -m streamlit run app.py` (16 pages).
- Data labels everywhere: **REAL BHARVELI DATA**, **SIMULATED DATA**, **SYNTHETIC (GENERATED) DATA** — never mixed.
- No grade, tonnage, reserve or production is invented for real targets; human review is mandatory; drilling is
  never authorised.
- Documentation: `docs/final_documentation/` (+ `reports/`, `diagrams/`) and `VIVA_PREPARATION/`.
- Tests: `python -m pytest tests -q` → 339 passed, 38 skipped (SDV-dependent), 0 failed.
