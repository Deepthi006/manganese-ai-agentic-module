# Bharveli Exploration Dashboard — Integration Handover

> **Superseded in part (30 Nov 2026).** The Bharveli data is now processed by the six agents in REAL_BHARVELI mode, and the dashboard has 16 pages. Statements below that the Bharveli page is separate from the agent pipeline, and the `plotly==5.22.0` warning (now fixed in `requirements.txt`), describe the earlier version. See `SYSTEM_ARCHITECTURE.md` and `TEAM_DATA_INTEGRATION.md` (final sections) for the current design.

The **Bharveli Exploration** page adds the team's **real** Bharveli prospectivity targets to the existing
Streamlit dashboard. It is a read-only display: it reads the team GeoJSON and supporting JSON files, never
writes to `incoming_team_data/`, and never mixes in simulated grades, tonnage or production.

## 1. Files created or modified

| File | Status | What it contains |
|---|---|---|
| `dashboard/services/bharveli_service.py` | **New** | Read-only loader: `load_targets()` (15 targets, polygons, SHAP drivers, indicator means), `load_context()` (QC result, known gaps, OSM known workings), `TeamDataError`, labels `DATA_LABEL` and `SCORE_NOTE` |
| `dashboard/views/bharveli.py` | **New** | The page: KPI cards, target selector, tabs *Map & targets*, *Target ranking*, *Target details*, *Data & provenance* |
| `tests/test_stage6_bharveli.py` | **New** | 18 tests (loader, exact TGT_001 values, charts, page rendering, no simulated values, workflow diagram) |
| `dashboard/components/charts.py` | Modified (additions only) | `PRIORITY_COLORS`, `_rgba()`, `target_map()`, `target_ranking()`, `shap_bar()` appended at the end |
| `dashboard/components/theme.py` | Modified (additions only) | `PALETTE["teal"]`; CSS classes `.mx-real`, `.mx-sim`, `.mx-flow`, `.mx-node`, `.mx-arrow` |
| `dashboard/views/control_centre.py` | Modified | Six-agent workflow diagram (`_workflow()`, `_node()`), SIMULATED DATA badge and caption; new imports `html`, `PALETTE`, `step_outputs`, `review_store` |
| `app.py` | Modified | Imports `bharveli`, registers page `bharveli` (URL `/bharveli`), adds the **"Bharveli Exploration"** navigation section, adds the sidebar data-source legend |

No existing function was removed or renamed. Documentation only: `docs/final_documentation/TEAM_DATA_INTEGRATION.md`
and this file.

## 2. Entry point and page files

- **Entry point:** `app.py` (uses `st.navigation`; every page is registered in its `PAGES` dict).
- **New page:** `dashboard/views/bharveli.py` → `render()`.
- **Updated page:** `dashboard/views/control_centre.py` (Agentic AI Control Centre).
- **Shared code the new page depends on:** `dashboard/services/__init__.py` (`BASE_DIR`),
  `dashboard/components/widgets.py` (`page_header`, `chart`), `dashboard/components/theme.py` (`badge`, `PALETTE`, CSS),
  `dashboard/components/charts.py` (`style`, `empty_figure`, the three new chart functions).

## 3. Data dependencies (all inside `incoming_team_data/`, read-only)

| File | Required? | Used for |
|---|---|---|
| `processed/vectors/prospectivity_targets.geojson` | **Required** | 15 target polygons and all target values (score, area, uncertainty, distance, SHAP drivers, indicator means) |
| `qa_reports/d1_qc_report.json` | Optional | QC result (PASS_WITH_GAPS, failing check) |
| `manifests/dataset_manifest.json` | Optional | Known data gaps and AOI definition |
| `reference/osm_quarries.json` | Optional | Outline of the known Bharveli mine working on the map |

If the GeoJSON is missing, the page shows an error message instead of crashing; missing optional files are
simply left out. To keep the team data elsewhere, set the environment variable `MANGANESE_TEAM_DATA` to that
folder (it must keep the same sub-paths). The map's dark basemap tiles need an internet connection.

## 4. Python packages

**No new packages were added.** The page uses Streamlit, Plotly and pandas, which the dashboard already uses.

> **Version note:** the map uses `plotly.graph_objects.Scattermap`, which requires **Plotly ≥ 5.24**. It was
> developed and tested with Plotly 6.3.0, Streamlit 1.50.0 and pandas 2.3.3. `requirements.txt` currently
> pins `plotly==5.22.0`; with that version the Bharveli map fails. Install a newer Plotly
> (`pip install "plotly>=5.24"`) or update that pin before integrating. `requirements.txt` was not changed.

## 5. Connection to the six-agent architecture

- The Bharveli page is **separate from the agent pipeline**. It does not call the six agents, the Stage 4
  orchestrator or the Stage 5 Decision Engine, and they do not read the Bharveli data.
- Reason: the agents need 16 fields per location (grade, tonnage, magnetic intensity, depth, iron %,
  production, demand, and so on). The team targets provide only prospectivity scores, uncertainty and
  satellite indicators, so feeding them in would require invented values.
- The **Agentic AI Control Centre** now shows the workflow visually:
  Dataset → 1 Data Validation → 2 Geological / 3 Resource / 4 Production Risk (parallel) →
  5 Exploration Decision → 6 Recommendation → Decision Engine → Human Review, with each step's real status
  and key output. It is labelled **SIMULATED DATA**.
- **Human review** is unchanged and mandatory on both sides; `drilling_authorised` remains false.
- The planned real-data connection (partial-evidence mode for the agents, a second orchestrator data source,
  Decision Engine ranking on supported criteria) is described in `TEAM_DATA_INTEGRATION.md` §6 and is not
  yet implemented.

## 6. Run commands (Windows PowerShell, from the project root)

```
cd <path-to>\Manganese_AI_Capstone
python -m streamlit run app.py
```

Open http://localhost:8501 and choose **Bharveli Exploration → Bharveli Targets (real data)**
(direct URL: http://localhost:8501/bharveli). Tests:

```
python -m pytest tests/test_stage6_bharveli.py tests/test_stage6_dashboard.py -q
```

Last verified result: 18/18 and 87/87 passed.

## 7. Files teammates must preserve

- **The whole `dashboard/` package**, especially the seven files in §1 and the shared modules in §2.
  Keep the theme additions: other code uses `PALETTE["teal"]` and the `real`/`sim` badge styles.
- **`app.py`** — the `bharveli` import, the `PAGES["bharveli"]` entry, the "Bharveli Exploration"
  navigation section and the sidebar legend. When merging with another version of `app.py`, add these lines
  rather than replacing the file.
- **`incoming_team_data/`** with the four files in §3, unmodified, at the same relative paths.
- **`tests/test_stage6_bharveli.py`** — guards the exact TGT_001 values and the real/simulated separation.
- **Existing agents, orchestrator, Decision Engine, `data/` datasets and the Human Review database
  logic** — the workflow diagram reads their outputs and must not be altered by this integration.

## Integration steps

1. Copy the files from §1 (and `incoming_team_data/` if teammates don't already have it) into the same paths.
2. Merge the `app.py`, `theme.py`, `charts.py` and `control_centre.py` changes as additions; don't replace
   teammates' versions wholesale.
3. Make sure Plotly ≥ 5.24 is installed (§4).
4. Run the tests in §6, then launch the dashboard and check the Bharveli page and the Agentic AI workflow.
5. Keep the data labels: **REAL BHARVELI DATA** versus **SIMULATED DATA**. The score is an uncalibrated
   relative prospectivity percentile, not a probability of manganese, and targets are not confirmed reserves.
