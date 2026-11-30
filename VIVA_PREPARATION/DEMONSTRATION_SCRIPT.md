# Demonstration Script (8–10 minutes)

## Before the demo (5 minutes earlier)
1. Close heavy programs (the PC has had low-memory problems).
2. Open **your own** PowerShell window (not inside Claude Code):
   ```
   cd <path-to>\Manganese_AI_Capstone
   python -m streamlit run app.py
   ```
3. Open http://localhost:8501. Internet is needed only for the OpenStreetMap background tiles; polygons still draw without it.
4. Open **Bharveli Exploration Map** once so the six agents' real run is cached (takes < 1 second).

---

## 0:00–1:00 · Project Overview (page *Project Overview*)
- **Say:** "My part is Agentic AI and Generative AI. The system works on three separate data modes."
- **Show:** the three cards (REAL teal, SIMULATED amber, SYNTHETIC blue) and the KPI row: 15 real targets,
  agent pipeline PARTIAL, top target TGT_001, drilling authorised *Never*.
- **Explain PARTIAL:** two agents honestly report that grade/tonnage/production do not exist in real data.

## 1:00–2:30 · Bharveli Exploration Map
- **Click:** sidebar → *Bharveli Exploration Map*.
- **Show:** the 15 polygons, the orange MOIL mine outline, hover TGT_001 (score 0.9420, 7 ha, 251 m).
- **Open:** "How to read: Bharveli exploration map" → explain colours, polygons = **model predictions**, mine
  outline = **observed**.
- **Say:** "The score is a relative, uncalibrated percentile — not a probability of manganese, and these are
  not reserves."

## 2:30–4:00 · Six-Agent Control Centre (REAL tab)
- **Click:** *Six-Agent Control Centre* → tab **REAL Bharveli run** → **Run six agents on real data**.
- **Show:** the workflow diagram: validation 90/100 → geology / resource / risk in parallel → decision →
  recommendation → Decision Engine → Human Review. Point at the amber PARTIAL borders.
- **Expand:** *Resource Assessment Agent* → `grade_status: UNAVAILABLE` — "we never invent tonnage".

## 4:00–5:00 · Agent Execution Trace
- **Click:** *Agent Execution Trace*.
- **Show:** Gantt chart (agents 2–4 overlap = parallel), dependency graph, attempts = 1, audit log.
- **Say:** "Every step is timed, dependency-checked, retried once on unexpected errors and logged."

## 5:00–6:30 · Target Ranking
- **Click:** *Target Ranking*.
- **Show:** composite breakdown (each bar = 6 weighted criteria), then tab *Rank stability*.
- **Say:** "Team scores are nearly equal, so proximity to the mine separates targets — a documented brownfield
  choice. Monte-Carlo shows the top five are statistically tied; Tier 3 never reaches the top five.
  Sensitivity: ±20 % weight changes keep Spearman ≥ 0.99."

## 6:30–7:30 · Target Analysis + SHAP
- **Click:** *Target Analysis* → TGT_001 → tab *2 Geology & SHAP*.
- **Show:** explanation text and SHAP chart (lineament density +1.916 teal, tpi −0.436 red).
- **Say:** "SHAP values are contributions in model units, not percentages."
- **Click:** tab *6 Recommendation* → field verification and mapping, evidence list, PENDING_HUMAN_REVIEW.

## 7:30–8:30 · Human Review
- **Click:** *Human Review* → tab **REAL Bharveli targets** → select TGT_006.
- **Show:** recommendation, evidence, uncertainty, missing evidence.
- **Do:** name "Demo Reviewer", choose *Request further investigation*, comment "0.24 ha — verify it is not
  noise", **Record**. Show the audit history row with timestamp and drilling_authorised = False.

## 8:30–9:30 · Generative AI
- **Click:** *Synthetic Data Quality*.
- **Show:** 17/17 criteria, 0 schema violations, median KS 0.046, 0 exact copies, DCR ratio 1.02; KS chart with
  the three amber columns.
- **Say:** "Synthetic rows are generated from simulated data — not geological observations — and I report the
  columns that differ."

## 9:30–10:00 · Provenance and close
- **Click:** *Data Quality & Provenance* → evidence availability (UNAVAILABLE rows) and the SHA-256 provenance.
- **Close:** "The system turns real satellite targets into transparent, uncertainty-aware, human-reviewed
  recommendations, without inventing data."

---

## Backup answers during the demo
- *Map tiles not loading?* → "Internet needed for tiles; polygons are real coordinates."
- *Page slow?* → first real run is cached; simulated runs take a few seconds.
- *Examiner asks for the code* → `agents/geological_analysis_agent.py` (`_run_real`), `decision_engine/real_mode.py`.

## Manual visual verification checklist (screenshots could not be automated)
- [ ] Sidebar shows six sections and the three coloured data-source badges.
- [ ] Project Overview: three data-mode cards and real KPI row.
- [ ] Bharveli Map: 15 polygons + orange mine outline; hover works; "How to read" expander opens.
- [ ] Target Ranking: stacked bars sum to the composite; rank-interval chart; sensitivity table.
- [ ] Target Analysis: six agent tabs; SHAP chart colours (teal positive, red negative); location map.
- [ ] Control Centre: SIMULATED tab runs; REAL tab runs and shows the workflow with amber PARTIAL nodes.
- [ ] Execution Trace: Gantt, dependency graph renders, audit table; SIMULATED switch works.
- [ ] Decision Engine: SIMULATED tab and REAL tab charts.
- [ ] Generative AI and Synthetic Data Quality: VERIFIED badge, KS chart, heatmap, zone bars, PNG plots.
- [ ] Resource / Production Risk: REAL tabs show UNAVAILABLE / official supply chart.
- [ ] Human Review: both tabs; recording a real decision adds an audit row.
- [ ] Data Quality & Provenance and Reports & Downloads: tables, downloads work.
