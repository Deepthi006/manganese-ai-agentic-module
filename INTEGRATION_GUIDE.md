# Team Integration Guide — Agentic AI + Generative AI module

For teammates who want to run, extend or connect their own module to this one.

## 1. Get it running (10 minutes)

```bash
git clone <repo-url> manganese-ai && cd manganese-ai
python -m venv .venv && .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest                                          # must pass before you change anything
python -m streamlit run app.py
```

Python 3.11. Do **not** install `requirements-stage2.txt` into this environment (SDV needs NumPy < 2).

## 2. How the pieces fit

```
team GeoJSON ──► integration/bharveli_adapter.py ──┐
simulated / synthetic CSV ─────────────────────────┤
                                                    ▼
                         engine/orchestrator.py  (mode = REAL_BHARVELI | SIMULATED | SYNTHETIC)
                1 Data Validation (critical) → 2 Geological | 3 Resource | 4 Production Risk (parallel)
                                           → 5 Exploration Decision → 6 Recommendation
                                                    ▼
              decision_engine/ (Stage 5 for simulated · real_mode.py for real) → Human Review (SQLite)
                                                    ▼
                                    dashboard/ (Streamlit, 16 pages)
```

Diagrams: `docs/final_documentation/diagrams/ARCHITECTURE_AND_WORKFLOW_DIAGRAMS.md`.

## 3. Contracts you can rely on

**Agent result** (`agents/base_agent.py::AgentResult`): `agent_name`, `status` (SUCCESS | PARTIAL | FAILED),
`outputs` (dict), `errors`, `warnings`, `timestamp`, `duration_s`, `input_summary`.

**Mode switch:** put `"data_mode": "REAL_BHARVELI"` in the input dict → the agent's `_run_real()` runs;
absent / `SIMULATED` / `SYNTHETIC` → the original `_run()`. Never mix modes in one run.

**Real input contract** (`BharveliDataset.to_agent_inputs(run_id)`):
`data_mode`, `run_id`, `real_targets` (list of validated target dicts), `adapter_issues`, `adapter_excluded`,
`provenance` (incl. `source_sha256`), `real_context` (QC, known gaps, workings, official panels),
`unavailable_evidence`.

**Target record fields:** `target_id`, `score`, `score_max`, `uncertainty`, `area_ha`, `dist_to_known_working_m`,
`surface_analogue_score`, `geologic_setting_score`, `centroid_lon`, `centroid_lat`, `priority`, `shap_drivers`
(`feature`, `shap`, `modality`, `direction`), `feature_means`, `missing_fields`, `source_reference`.
Missing values are `None` — never filled.

**Simulated input contract:** `schemas/input_schema.json` (16 required columns, enums and ranges).

**Programmatic use:**

```python
from engine.orchestrator import ManganeseOrchestrator
from decision_engine.real_mode import RealDecisionEngine

result = ManganeseOrchestrator(mode="REAL_BHARVELI").run()     # or ManganeseOrchestrator() for simulated
report = RealDecisionEngine(result, scenario="baseline").run()   # ranking, Monte-Carlo, sensitivity, gating
```

## 4. Integrating YOUR module

| You provide | Do this |
|---|---|
| **New / updated Bharveli targets** (same GeoJSON schema) | Replace `incoming_team_data/processed/vectors/prospectivity_targets.geojson` (or point `MANGANESE_TEAM_DATA` at your folder). Run `python -m pytest tests/test_real_integration.py` — tests that pin TGT_001's exact values will flag the change; update them deliberately. |
| **A different study area** | Same GeoJSON schema + a manifest with `spatial_extent.wgs84_bounds`; the adapter checks coordinates against it. |
| **Drilling / assay data** | Match the data contract in `ResourceAssessmentAgent.DRILLING_DATA_CONTRACT` (collar, survey, assay, lithology, density). Extend `_run_real()` of the Resource Assessment Agent; do not estimate without these tables. |
| **Tabular data like the simulated set** | Conform to `schemas/input_schema.json`, set `data_source`, upload in *Dataset Management* or pass `ManganeseOrchestrator(dataframe=df)`. |
| **A new agent** | Subclass `BaseAgent`, implement `_run()` (and `_run_real()` if it supports real data), register it in the orchestrator, add a `STEP_DEPENDENCIES` entry and tests. |
| **A new dashboard page** | Add `render()` in `dashboard/views/`, register it in `app.py` (`PAGES` + `st.navigation`), keep the REAL/SIMULATED/SYNTHETIC badge, add an AppTest test. |

## 5. Files to keep intact when merging

- `agents/base_agent.py` (dispatch + status contract), `agents/modes.py`
- `engine/orchestrator.py` (`STEP_DEPENDENCIES`, report folders — real reports go to `outputs/real_bharveli/`)
- `integration/bharveli_adapter.py`, `decision_engine/real_mode.py`
- `dashboard/services/review_service.py` — the `CHECK (drilling_authorised = 0)` constraint must stay
- `app.py` navigation and the sidebar data-source legend; `dashboard/components/theme.py`
- `tests/` — run the full suite before every merge

## 6. Rules (please keep them)

1. Never invent grade, tonnage, reserve or production for real targets — report them as unavailable.
2. Label every output REAL / SIMULATED / SYNTHETIC; never combine modes.
3. Prospectivity is a relative score, not a probability; SHAP values are not percentages.
4. Human review stays mandatory; nothing authorises drilling.
5. Treat `incoming_team_data/` as read-only.
6. Do not relax test thresholds to make tests pass; report failures.

## 7. Stage 2 (regenerating synthetic data)

Only needed to *regenerate* synthetic data (the app reads saved outputs):

```bash
python -m venv .venv-stage2 && .venv-stage2\Scripts\pip install -r requirements-stage2.txt
.venv-stage2\Scripts\python generative_ai\data_generator.py      # default strategy: zone_hierarchical
.venv-stage2\Scripts\python -m pytest tests/test_stage2_synthetic.py tests/test_stage2_hierarchical.py
python generative_ai/validation_report.py                         # main env: independent validation
```
