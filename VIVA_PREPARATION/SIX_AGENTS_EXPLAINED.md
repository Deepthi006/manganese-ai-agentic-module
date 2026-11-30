# The Six Agents Explained

All six agents inherit from `BaseAgent` (`agents/base_agent.py`). The base class gives every agent the same
contract:

- **Input:** a Python dict (shared run context).
- **Output:** an `AgentResult` with `agent_name`, `status` (SUCCESS / PARTIAL / FAILED), `outputs`, `errors`,
  `warnings`, `timestamp`, `duration_s` and `input_summary`.
- **Mode switch:** `BaseAgent._dispatch()` calls the original `_run()` for SIMULATED/SYNTHETIC data and the new
  `_run_real()` for REAL_BHARVELI data. The simulated code was not changed (regression tests prove its outputs
  are identical).
- **Communication:** agents never call each other. The **orchestrator** passes each agent's `outputs` into the
  next agent's input dict (e.g. `geological_analysis_outputs`, `decision_outputs`). This is a *blackboard /
  pipeline* pattern: shared context, explicit dependencies.

---

## Agent 1 — Data Validation Agent (`agents/data_validation_agent.py`) — CRITICAL

**What / why.** Checks the data before anyone uses it. Bad data → wrong decisions, so this agent can **stop the
whole pipeline**.

**Receives.** Simulated: a DataFrame. Real: the adapter's validated targets, adapter issues, team QC report,
provenance.

**Processing.**
- Simulated: schema (16 required columns), numeric types, value ranges, valid categories, logic rules,
  duplicates, missing values → quality score; below 50 % the pipeline halts.
- Real: independent second check of every target — duplicates, required fields, ranges ([0, 1] for scores),
  consistency (score ≤ score_max, polygon area vs area_ha), field completeness, team QC, and an **evidence
  availability matrix** (what exists, what does not).
- Quality score (real) = 100 − 5×errors − 0.5×warnings − 10×failed team QC − 10×(1 − completeness) − 2×range/logic
  violations.

**Output.** `is_valid`, `quality_score`, `validated_targets`, `evidence_availability`, `team_qc`, warnings.

**Technique.** Rule-based data-quality validation (schema + range + consistency checks), weighted penalty score.

**Bharveli example.** 15/15 valid, 0 duplicates, quality **90/100**; the only penalty is the team's failed
`geology_vectors_present` check (no GSI geology map). Grade, tonnage, magnetics → `UNAVAILABLE`.

---

## Agent 2 — Geological Analysis Agent (`agents/geological_analysis_agent.py`)

**What / why.** Explains the geology behind each location.

**Simulated processing.** Per-zone statistics; zone ranking = 40 % mean grade + 30 % prospectivity + 20 % share of
high-grade records + 10 % magnetics (normalised); rock-type Mn potential; rule-based anomaly flags (e.g. grade
> 60 %).

**Real processing.** For each target: prospectivity rank, the two team sub-scores compared with the portfolio
median, **SHAP drivers** split into positive/negative and grouped by sensing modality (structure, optical, SAR,
terrain), uncertainty vs median, footprint size → a plain-English **explanation** with supporting reasons and
cautions. Portfolio: feature importance (Σ|SHAP|), modality share.

**Output.** `target_analyses` (explanation, reasons, cautions, SHAP lists), `feature_importance`,
`modality_importance_share`, `evidence_limitations`.

**Technique.** Descriptive statistics + explainable-AI aggregation of SHAP values (Shapley additive
explanations from the team's model).

**Bharveli example.** *"TGT_001 is #1 of 15 by prospectivity score (0.9420). Supporting evidence: strongest support
is structural (lineament_density, SHAP +1.916); geologic-setting 0.934 and surface-analogue 0.950 are at or above
the portfolio median; lies 251 m from the known MOIL working. Cautions: largest negative contribution: tpi_m
(SHAP −0.436, terrain)."* Structure carries **62 %** of total |SHAP|.

---

## Agent 3 — Resource Assessment Agent (`agents/resource_assessment_agent.py`)

**What / why.** Estimates how much manganese there is — *only if the data allows it*.

**Simulated processing.** Contained Mn = tonnage × grade; category by uncertainty (Measured < 20 %, Indicated
20–45 %, Inferred > 45 %, JORC-*inspired*); stage confidence factor; economic flags (grade ≥ 35 %).

**Real processing.** Inspects what evidence exists. No assays, drillholes or density → grade, tonnage and contained
metal are `None` with status **UNAVAILABLE**, category **NOT_CLASSIFIABLE**, agent status **PARTIAL**. It shows
the **official declared figures of the existing MOIL Balaghat mine** (reserves 13,577,198 t, 1 Apr 2024) as
*context only — not about the targets*, and publishes a **drilling data contract** (collar, survey, assay,
lithology, density tables) so drilling data can be added later.

**Technique.** Resource accounting (simulated); evidence-sufficiency check (real).

**Why this matters.** Inventing tonnage from a satellite score would be scientifically wrong and misleading.

---

## Agent 4 — Production Risk Assessment Agent (`agents/production_risk_agent.py`)

**Simulated processing.** Supply gap = demand − production; risk score = 100 × (0.40·gap score + 0.30·uncertainty +
0.30·stage risk); levels CRITICAL (> 500 kt/yr gap), HIGH, MEDIUM, LOW.

**Real processing.** Undeveloped targets have no production → target level **NOT_APPLICABLE**. The simulated
production data is **not used** (`simulated_data_used = False`). Instead it computes a **national supply context
from official statistics** (`reference/production_panel.csv`, IBM / MOIL):
import dependence = imports / (production + imports − exports). Result: 60 %, 61 %, 72 %, 62 % for FY 2019-20 …
2022-23 → level HIGH; MOIL production growth (CAGR) 12 %. MOIL targets are labelled "plan, not actual".

**Status.** PARTIAL (honest: target-level risk cannot exist).

---

## Agent 5 — Exploration Decision Agent (`agents/exploration_decision_agent.py`)

**Simulated processing.** Composite = 40 % prospectivity + 35 % resource + 25 % (inverted) supply risk; tiers
PRIORITY ≥ 65, PROMISING ≥ 40.

**Real processing.** Requires Agent 1 and Agent 2 outputs (otherwise it **fails explicitly** — no fabricated
ranking). Uses the documented weighted model from `decision_engine/real_mode.py`:

| Criterion | Weight | Meaning |
|---|---|---|
| prospectivity | 0.35 | team score |
| geologic_setting | 0.20 | team sub-score |
| surface_analogue | 0.20 | team sub-score |
| certainty | 0.10 | 1 − uncertainty |
| brownfield_proximity | 0.10 | 1 − min(distance, 5 km)/5 km |
| evidence_completeness | 0.05 | share of supported fields present |

Missing criteria are not imputed: their weight is removed and the rest re-normalised. Grade/tonnage are never used.

**Bharveli example.** TGT_001 composite 0.9479 (prospectivity 0.330 + setting 0.187 + analogue 0.190 + certainty
0.096 + proximity 0.095 + completeness 0.050). Tiers: 5 / 5 / 5.

**Technique.** Multi-criteria decision analysis (weighted sum model) with re-normalisation.

---

## Agent 6 — Recommendation and Explanation Agent (`agents/recommendation_agent.py`)

**Simulated processing.** Text cards, portfolio actions, risk alerts from thresholds (e.g. survey ≥ 50).

**Real processing.** Rule table → action, using only actual outputs:

| Rule | Action |
|---|---|
| rank ≤ 5 and ≤ 1.5 km from the working | FIELD_VERIFICATION_AND_MAPPING |
| rank ≤ 5 | GEOLOGICAL_MAPPING_AND_GEOCHEMICAL_SAMPLING |
| rank 6–10 | GEOCHEMICAL_SAMPLING |
| rank > 10 | DESK_REVIEW |
| uncertainty in top quartile | + MODEL_REVALIDATION |
| area < 1 ha | + VERIFY_NOT_NOISE |

Each card lists its **evidence** (actual values), **cautions**, **missing evidence**, the **next investigation**,
`review_status = PENDING_HUMAN_REVIEW` and `drilling_authorised = False`.

**Bharveli example.** 5 field verification, 5 geochemical sampling, 5 desk review; e.g. TGT_006 (0.24 ha) gets
VERIFY_NOT_NOISE because 0.24 ha is only about 6 pixels of 20 m.

**Technique.** Rule-based natural-language generation (templates from evidence) — deterministic and auditable.

---

## How they work together (one run)

1. Orchestrator loads data (adapter for real data) and builds the shared input dict.
2. Agent 1 runs first — if it fails, everything stops.
3. Agents 2, 3, 4 run **in parallel** (`ThreadPoolExecutor`).
4. Agent 5 receives 1–4's outputs; Agent 6 receives everything.
5. The orchestrator records status, duration, attempts (1 retry for unexpected errors), dependencies and the audit
   log; the Decision Engine then adds uncertainty and sensitivity analysis; humans review.
