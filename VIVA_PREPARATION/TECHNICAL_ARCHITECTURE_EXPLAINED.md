# Technical Architecture Explained

Language: Python 3.11. Main libraries: pandas, numpy, scipy, plotly, streamlit, SDV (Stage 2 only), sqlite3
(standard library). No cloud services; everything runs locally.

## 1. Layers

| Layer | Folder / file | Responsibility |
|---|---|---|
| Data | `data/simulated`, `data/synthetic`, `incoming_team_data/` (read-only) | three data modes |
| Data generation | `data_generation/simulate_dataset.py` | Stage 1 simulated dataset |
| Generative AI | `generative_ai/` | Stage 2 GaussianCopula generation, quality evaluation, validation report |
| Integration | `integration/bharveli_adapter.py` | validate real GeoJSON → agent inputs + provenance |
| Agents | `agents/` | six specialist agents + `BaseAgent` + `modes.py` |
| Orchestration | `engine/orchestrator.py` | run order, parallelism, dependencies, retries, audit log, reports |
| Decision | `decision_engine/` | Stage 5 engine (simulated) and `real_mode.py` (real) |
| Services | `dashboard/services/` | analysis runs, real runs, reports, review DB, data loading |
| Frontend | `app.py`, `dashboard/views/`, `dashboard/components/` | Streamlit pages, charts, theme |
| Tests | `tests/` | 9 test files (unit, integration, regression, UI) |

## 2. Frontend (Streamlit)
- `app.py` builds the navigation with `st.navigation` (6 sections, 16 pages) and the sidebar (status, data-source
  legend, safety note).
- Each page is a `render()` function in `dashboard/views/`. Pages that have both simulated and real content use
  **tabs**: SIMULATED first (original, unchanged), REAL second.
- Charts are pure functions in `dashboard/components/charts.py` (Plotly; unit-tested without Streamlit).
- Theme: dark navy/charcoal with orange accent, teal for positive/real indicators (`theme.py`, CSS).
- State: `dashboard/state.py` — `st.session_state` per user; `st.cache_resource` caches saved reports and the
  first real run (keyed by the GeoJSON's path, mtime and size).

## 3. Backend: agents and orchestrator
- **BaseAgent** wraps every agent: timing, exception handling, result packaging, and mode dispatch
  (`_run` vs `_run_real`). Critical agents re-raise to halt the pipeline.
- **Orchestrator** (`ManganeseOrchestrator`):
  - `mode`: SIMULATED / SYNTHETIC / REAL_BHARVELI.
  - Step 1 validation (critical) → steps 2a/b/c in a `ThreadPoolExecutor` (parallel) → step 3 → step 4.
  - `STEP_DEPENDENCIES` declared; each step records `depends_on` and `dependencies_met`.
  - **Retry:** non-critical agents that fail with an *unexpected* exception are retried once; deliberate
    `AgentError`s (e.g. missing dependency) are not retried; `attempts` is recorded; a failure is never
    reported as success.
  - `execution_context` (run id, versions, Python, order), `provenance` (source SHA-256), `audit_log`.
  - Overall status: SUCCESS, PARTIAL (some step partial/failed), FAILED (critical failure).
  - Reports: simulated → `outputs/reports/`; real → `outputs/real_bharveli/` (separate on purpose).

## 4. Data pipeline (real mode)
GeoJSON → `load_bharveli()`:
1. Read JSON safely, require a non-empty FeatureCollection.
2. Per feature: target_id present and unique; score numeric in [0, 1]; geometry Polygon/MultiPolygon, rings
   closed, ≥ 4 points, finite WGS84 coordinates → otherwise **excluded** (ERROR).
3. Optional fields missing / out of range / outside the study-area bbox / polygon area ≠ area_ha by > 25 % →
   kept with a WARNING. Missing values stay `None` — never filled.
4. SHAP drivers parsed; provenance (path, SHA-256, size, mtime, model/dataset versions) recorded.
5. `to_agent_inputs()` → the structured input contract (`data_mode`, `real_targets`, `adapter_issues`,
   `provenance`, `real_context`, `unavailable_evidence`).

## 5. Decision Engines
- **Stage 5 (simulated):** geological vs strategic scores, weights 0.30/0.30/0.15/0.25, risk decomposition,
  uncertainty bands, gating (e.g. Inferred + high uncertainty cannot be PRIORITY), sensitivity, scenarios.
- **Real mode:** weighted sum over 6 supported criteria with re-normalisation for missing ones; **Monte-Carlo
  rank stability** (2,000 seeded draws of score ~ Normal(score, uncertainty)); ±20 % weight sensitivity
  (Spearman, top-5 overlap); three scenarios; tiers by median rank; safety gating on every target.

## 6. Database and files
- **Human review:** SQLite `outputs/human_review/review_decisions.db` (path override `MANGANESE_REVIEW_DB`).
  Append-only history; latest row = current status; `CHECK (drilling_authorised = 0)` makes drilling
  authorisation **impossible at database level**; comments required for reject / further investigation.
- **Reports:** JSON (machine-readable), CSV (ranked targets), Markdown (human-readable).
- **Read-only inputs:** `incoming_team_data/` is never written; a test hashes the files before and after a run.

## 7. Quality assurance
- 9 test files, unit → integration → UI (Streamlit `AppTest`). Main environment: 339 passed, 38 skipped (SDV).
- Regression tests show simulated agent outputs are byte-identical with and without the new mode argument.
