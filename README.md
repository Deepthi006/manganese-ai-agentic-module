# manganese-ai-agentic-module

Agentic AI and Generative AI module for Manganese Exploration Intelligence System.

## Manganese Exploration Intelligence — Agentic AI + Generative AI module

Multimodal AI-Based Manganese Exploration, Resource Estimation and Supply Risk Assessment (B.Tech CSE AIML capstone).
This module contains **six specialist agents**, an **orchestrator**, two **decision engines**, a validated
**real-data adapter** for the Bharveli targets, a **synthetic-data (Generative AI)** pipeline, and a
**Streamlit dashboard** (16 pages).

> **Data modes — always labelled, never mixed.**
> **REAL BHARVELI DATA**: 15 exploration targets from the team's satellite prospectivity model (relative,
> uncalibrated scores; *not* probabilities of manganese; *not* reserves).
> **SIMULATED DATA**: Stage 1 demonstration dataset. **SYNTHETIC DATA**: generated from the simulated seed.
> No grade, tonnage, reserve or production value is invented for real targets. Human geological review is
> mandatory; the system never authorises drilling.

---

## Quick start (local)

Requires **Python 3.11** (tested 3.11.9).

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS/Linux:  source .venv/bin/activate
pip install -r requirements-dev.txt         # runtime + pytest  (runtime only: requirements.txt)
python -m pytest                            # expected: all pass; Stage 2 SDV tests are skipped
python -m streamlit run app.py              # http://localhost:8501
```

Command-line runs (no dashboard):

```bash
python run_real_bharveli.py                 # six agents on REAL Bharveli data + real Decision Engine
python run_stage4.py                        # six agents on SIMULATED data (saves outputs/reports/)
python run_stage5.py --no-save              # SIMULATED Stage 4 + Stage 5 Decision Engine
python generative_ai/validation_report.py   # independent validation of the saved synthetic data
```

## Entry point

| Purpose | File |
|---|---|
| **Streamlit app (deployment entry point)** | `app.py` |
| Streamlit theme / server settings | `.streamlit/config.toml` |
| Real-data CLI | `run_real_bharveli.py` |
| Simulated CLI | `run_stage4.py`, `run_stage5.py` |

## Project layout

```
app.py                      Streamlit entry point (navigation, sidebar)
agents/                     six agents + BaseAgent (mode dispatch) + modes.py
engine/orchestrator.py      orchestrator: modes, parallel step, dependencies, retries, audit log
decision_engine/            Stage 5 engine (simulated) + real_mode.py (real Bharveli)
integration/                bharveli_adapter.py — validated, read-only real-data adapter
dashboard/                  views (pages), components (charts, theme), services (runs, reports, review DB)
generative_ai/              Stage 2 generator (zone_hierarchical GaussianCopula), evaluation, validation report
data_generation/            Stage 1 simulated-data generator
data/simulated, data/synthetic   datasets used by the app
incoming_team_data/         ONLY the 6 team files the app reads (read-only copies)
outputs/                    saved reports; Stage 2 plots/reports (read by the dashboard)
schemas/                    input schema (JSON Schema)
tests/                      unit, integration, regression and Streamlit UI tests
tools/                      build_submission_reports.py, build_deploy_package.py
docs/                       final documentation, diagrams, generated reports
VIVA_PREPARATION/           explanations, 60 viva Q&A, demonstration script
```

## Required data files

| File | Used by |
|---|---|
| `incoming_team_data/processed/vectors/prospectivity_targets.geojson` | **required** for all real-mode features |
| `incoming_team_data/manifests/dataset_manifest.json` | study-area bbox, known data gaps (optional) |
| `incoming_team_data/qa_reports/d1_qc_report.json` | team QC status (optional) |
| `incoming_team_data/reference/osm_quarries.json` | known-working outline on the map (optional) |
| `incoming_team_data/reference/production_panel.csv` | official supply context, Production Risk agent (optional) |
| `incoming_team_data/reference/resource_reference.json` | official MOIL mine figures, context only (optional) |
| `data/simulated/manganese_simulated_dataset.csv` | **required** for simulated pages and runs |
| `data/synthetic/*`, `outputs/stage2_plots/*`, `outputs/stage2_validation/*` | Generative AI pages |

The team folder location can be overridden with the environment variable `MANGANESE_TEAM_DATA`.
All paths are resolved relative to the project folder — no machine-specific paths are needed.

## Dependencies

| File | Purpose |
|---|---|
| `requirements.txt` | runtime (numpy, pandas, scipy, plotly ≥ 5.24, streamlit ≥ 1.40) — what a host installs |
| `requirements-dev.txt` | runtime + pytest |
| `requirements-stage2.txt` | **separate** environment for regenerating synthetic data (SDV 1.11 needs NumPy < 2) |

## Deployment (Streamlit Community Cloud or any host)

1. Push this folder to a GitHub repository (the `.gitignore` already excludes caches, virtual environments,
   runtime databases and the large team archive, except the six required files).
2. On the host, set **main file = `app.py`**, Python **3.11**; dependencies come from `requirements.txt`.
3. See `DEPLOYMENT_CHECKLIST.md` for hosting caveats (ephemeral storage for the review database, map tiles,
   public visibility of team data).

## Documentation

- Teammates start here: **`TEAMMATE_HANDOVER.md`** · contracts: **`INTEGRATION_GUIDE.md`** · Deployment: **`DEPLOYMENT_CHECKLIST.md`**
- Architecture and results: `docs/final_documentation/` (start with `FINAL_PROJECT_REPORT.md`)
- Viva and demo: `VIVA_PREPARATION/`
- Earlier stage-by-stage README: `docs/PROJECT_STAGES_README.md`
