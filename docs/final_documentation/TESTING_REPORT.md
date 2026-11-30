# Testing Report — Stage 7

**Date of verification:** 29 November 2026
**Environment:** Windows 11, Python 3.11.9, pytest 9.2.0, pandas 2.3.3, NumPy 2.3.3, Streamlit 1.50.0,
Plotly 6.3.0. SDV and CTGAN **not installed** at the time of Stage 7 (Stage 2 environment: see §10).

All numbers in this report come from commands executed during Stage 7. Earlier reported results
were not assumed; every suite was re-run.

> **Update — 30 November 2026.** Sections 1–8 are the original Stage 7 record (29 November, before
> Stage 2 was run). Stage 2 was subsequently implemented, generated and verified in a separate
> environment; the current Stage 2 results and the current totals for all suites are in **§9–§10**.

---

## 1. Summary

| Item | Result |
|---|---|
| Test files | 5 (`test_stage1_data.py`, `test_stage2_synthetic.py`, `test_stage4_orchestration.py`, `test_stage5_decision_engine.py`, `test_stage6_dashboard.py`) |
| Tests collected | **280** |
| Passed | **238** |
| Failed | **0** |
| Errors | **0** |
| Skipped | **42** (all in the Stage 2 suite) |
| Warnings | 4 (pytest deprecation notices, see §6) |
| Run time | ≈ 10 s for the full suite |
| End-to-end integration checks | **53 / 53 passed** |
| Command-line entry points checked | 7 / 7 exit code 0 |
| Dashboard server | started; health endpoint OK; 11 / 11 routes HTTP 200 |
| Syntax / import check | 60 Python files parsed; 31 modules imported without error |

Command used: `python -m pytest tests -v -rsfE` (with a JUnit XML record for exact counting).

## 2. Results by test suite

| Stage | Suite | Collected | Passed | Failed | Skipped |
|---|---|---|---|---|---|
| 1 — Dataset validation | `tests/test_stage1_data.py` | 25 | 25 | 0 | 0 |
| 2 — Synthetic data (Generative AI) | `tests/test_stage2_synthetic.py` | 55 | 13 | 0 | 42 |
| 3 — Individual agents | `tests/test_stage4_orchestration.py::TestIndividualAgents` | (9) | (9) | 0 | 0 |
| 4 — Agent orchestration | `tests/test_stage4_orchestration.py` | 48 | 48 | 0 | 0 |
| 5 — Decision Engine | `tests/test_stage5_decision_engine.py` | 68 | 68 | 0 | 0 |
| 6 — Streamlit dashboard | `tests/test_stage6_dashboard.py` | 84 | 84 | 0 | 0 |
| **Total** | | **280** | **238** | **0** | **42** |

The Stage 3 figures are a subset of the Stage 4 file and are not counted twice. **There is no
dedicated Stage 3 test file**; the nine `TestIndividualAgents` tests check each agent in isolation
(validation success and missing-column failure, geological zone ranking, resource portfolio
summary, risk levels, decision ranking and score range, recommendation summary and caveats). The
end-to-end checks in §3 add direct per-agent verification.

### What each suite covers

- **Stage 1 (25):** schema and required columns, unique IDs, no nulls, row count; value ranges;
  geological consistency (zones, coordinates inside zone boxes, supply-risk logic); statistical
  properties; metadata labels; quality-check function.
- **Stage 2 (13 passed):** simulated CSV exists/readable/shape, no nulls, `load_and_preprocess`
  behaviour, training-subset columns and types, outputs directory. **The 42 skipped tests** cover
  SDV metadata, synthetic generation, data types, missing values, ranges, categories, metadata and
  quality evaluation. Skip reasons: `SDV not installed` (36), `Synthetic CSV not generated yet` (3),
  `Distribution plot / Heatmap / Statistics CSV not generated yet` (3).
- **Stage 4 (48):** instantiation, successful pipeline, audit log, critical-validation halts
  (missing columns, too few rows, downstream not called), data flow between agents, partial
  failure, report persistence, individual agents, full 500-row pipeline.
- **Stage 5 (68):** configuration validation and experimental-weight label; input checks (failed
  Stage 4, missing/failed steps, dataset mismatch, saved-JSON loading); scoring (ranks, ordering,
  ranges, breakdown sums, geological score independent of risk, fixed normalisation, zero values);
  risk decomposition and interpretations; gating and missing evidence; mandatory human review;
  uncertainty; risk report; recommendations; sensitivity; persistence and CLI.
- **Stage 6 (84):** dataset loading, CSV/JSON upload parsing and rejection, profiling, validation via
  the Data Validation Agent; live orchestrator + Decision Engine integration, progress reporting,
  duplicate-run blocking (including three concurrent runs); saved-report loading (missing, corrupt,
  failed, test and mismatched reports); review persistence and constraints; report tables and
  downloads; Stage 2 status never "complete"; Plotly chart builders; Streamlit AppTest for app
  start-up, all ten sections, missing-report handling, validation button, Run Analysis, and the
  human review form.

## 3. End-to-end integration test

A standalone verification script (kept outside the repository so it could not alter project files)
exercised the full chain on the existing 500-row simulated dataset:

**Simulated dataset → Data Validation → Geological Analysis → Resource Assessment → Production Risk
→ Exploration Decision → Recommendation → Orchestrator → Decision Engine → Streamlit dashboard.**

Result: **53 of 53 checks passed.** Main checks:

| Area | Verified |
|---|---|
| Dataset | 500 × 19, all rows `SIMULATED` |
| Orchestrator | status SUCCESS; six steps, all SUCCESS; audit log of 6 entries with validation first; 7-section final report; JSON-serialisable |
| Data passing | Each agent re-run directly with the same inputs produced outputs identical to those inside the orchestrator report (validation, geological, resource, risk, decision, recommendation); the recommendation summary cites the decision agent's tier counts |
| Agent arithmetic (independent re-derivation, all 500 rows) | contained Mn = tonnage × grade/100; resource categories at 20 / 45 % uncertainty; supply gap = max(demand − production, 0); risk levels at 500 / 200 / 50 kt/yr; agent risk-score formula; Stage 4 ranking ordered with ranks 1–500 |
| Decision Engine scoring (independent re-derivation, all 500 rows) | strategic and geological scores recomputed from the documented formulas — maximum absolute difference 0.0017 points; breakdowns sum to totals; risk decomposition reconstructs the agent score |
| Decision Engine outputs | 500 unique ranks, sorted; low ≤ base ≤ high for every uncertainty range; contained-Mn total equals Resource Agent total (840.94 Mt); risk counts equal the Risk Agent counts; 10 target cards + portfolio recommendations |
| Determinism | A fresh ranking is identical to the saved `ranked_targets_20261129T163537Z_baseline.csv`; the two saved ranked-target CSVs from separate runs have identical SHA-256 checksums |
| Safety | every target and every recommendation has `human_review_required` / `requires_human_review` = true and `drilling_authorised` = false; the string `"drilling_authorised": true` does not appear anywhere in the decision report |
| Input validation | JSON upload validated; CSV with out-of-range grades reports a range violation; missing required column → FAILED without crash; orchestrator halts (0 steps) on critical validation failure |
| Dashboard | `app.py` starts without exceptions; all 10 sections render with live results; Overview metrics equal module values (500 locations, 23.74 % mean grade, 0 PRIORITY, 90.5 % coverage, 302 shortage / 198 surplus locations); Decision page shows 500 targets and max strategic priority 63.1; a review submitted through the form is stored and `drilling_authorised` stays false |

### Key simulated results observed (baseline scenario)

These describe the simulated dataset only — they are **not** real discoveries or resource estimates.

| Quantity | Value |
|---|---|
| Data quality score (Data Validation Agent) | 100 % |
| Top geological zone (Geological Agent) | Bastar_Craton (score 34.35) |
| Resource categories | 102 Measured, 156 Indicated, 242 Inferred |
| Economic prospects (grade ≥ 35 %) | 0 — maximum simulated grade is 31.95 % |
| Total contained Mn (simulated) | 840.94 Mt; illustrative range 490.46–1191.41 Mt; 47.65 % in Inferred |
| Risk levels | 50 CRITICAL, 92 HIGH, 115 MEDIUM, 243 LOW |
| Portfolio production coverage | 90.5 % |
| Stage 4 decision tiers | 92 PRIORITY, 358 PROMISING, 50 LOW_PRIORITY |
| Stage 5 decision tiers | 0 PRIORITY, 216 PROMISING, 284 LOW_PRIORITY, 0 REVIEW_REQUIRED |
| Stage 5 top target | MN-LOC-0436 (Bastar_Craton), strategic priority 63.1 |
| Weight sensitivity (±20 %) | robustness HIGH — minimum Spearman 0.9949, top-10 unchanged |
| Stage 5 vs Stage 4 ranking | Spearman 0.8232; top-10 overlap 6/10 |
| `risk_averse` scenario | 31 PRIORITY, 361 PROMISING, 108 LOW_PRIORITY |

The difference between Stage 4 (92 PRIORITY) and Stage 5 (0 PRIORITY) is explained by Stage 5's
fixed normalisation bounds: Stage 4 divides each criterion by the dataset maximum, so the best
simulated location always scores near the top of the scale, whereas Stage 5 compares against fixed
bounds (for example a 46 % Mn grade scale), and no simulated location has a high grade.

## 4. Command-line verification

| Command | Exit code | Observation |
|---|---|---|
| `python verify_stage1.py` | 0 | all Stage 1 artefact checks PASS |
| `python run_stage4.py --no-report` | 0 | status SUCCESS, six agents OK |
| `python engine/orchestrator.py --no-report` | 0 | status SUCCESS, six agents OK |
| `python run_stage5.py --no-save` | 0 | 216 PROMISING / 284 LOW_PRIORITY; top MN-LOC-0436 (63.1) |
| `python run_stage5.py --from-report outputs/reports/orchestration_report_20261129T120456Z.json --no-save` | 0 | same ranking from the saved report |
| `python run_stage5.py --scenario risk_averse --no-save` | 0 | 31 PRIORITY |
| `python run_stage5.py --help` | 0 | usage printed |

Not executed (by design): `data_generation/simulate_dataset.py` (would overwrite the dataset),
`run_stage4.bat` (saves a report and waits on `pause`), Stage 2 generator scripts (SDV missing).

## 5. Dashboard verification

| Check | Result |
|---|---|
| `streamlit run app.py --server.headless true` | server started; `/_stcore/health` returned `ok` after ≈ 1.2 s |
| Routes `/`, `/overview`, `/dataset`, `/generative-ai`, `/geological`, `/resource`, `/production-risk`, `/control-centre`, `/decision-engine`, `/reports`, `/human-review` | all HTTP 200; no errors in the server log |
| Page scripts (Streamlit AppTest) | all ten sections render without exceptions, with saved and with live results |
| Run Analysis | executes the real orchestrator + Decision Engine; duplicate runs blocked |
| Downloads | ranked-targets CSV, decision JSON, orchestration JSON, Markdown summary, review CSV — payloads verified by tests |
| Human review | explicit decision required; persisted to SQLite; database rejects `drilling_authorised` ≠ 0 |
| Stage 2 section | at Stage 7 showed `PENDING_VERIFICATION`; now evaluates the 17 acceptance criteria from the saved quality report and shows `VERIFIED_AGAINST_SIMULATED_SEED` (see §10) |

Limitation of this verification: pages were rendered programmatically (AppTest) and over HTTP; no
screenshots were taken and visual appearance in a browser was not inspected during Stage 7.

## 6. Known warnings

| Warning | Count | Source | Impact |
|---|---|---|---|
| `PytestRemovedIn10Warning: Class-scoped fixtures defined as instance methods are deprecated` | 4 | `tests/test_stage4_orchestration.py` (class fixtures `pipeline_result`, `full_result`) | None under pytest 9 (tests use the fixture return value); must be fixed before upgrading to pytest 10 |

## 7. Integrity of existing files

SHA-256 checksums of the dataset, its metadata and all saved reports were recorded before testing.
After the runs, the only changed files were the three Stage 4 test reports
(`orchestration_report_TEST-SAVE.json`, `…TEST-JSON.json`, `…TEST-DISCLAIMER.json`), which the Stage 4
suite rewrites by design; they were restored from a backup taken beforehand, and all 10 checksums
then matched. The dataset was not modified. No review database was created in `outputs/` (tests use
temporary databases).

## 8. Limitations of the testing

- At the time of Stage 7, Stage 2 was pending (42 tests skipped). This is superseded by §10.
- There is no dedicated Stage 3 test file (agent tests are inside the Stage 4 file).
- The Stage 4 `TestPartialFailure` test sets an invalid zone value, which does not actually make the
  Geological Agent fail, so the non-critical-failure path is only weakly exercised by that test.
- All tests use simulated data; correctness is verified against the documented formulas, not
  against real geological ground truth.
- The `requirements.txt` pinned versions were not installed or tested; the verified environment
  uses newer versions (see `INSTALLATION_AND_EXECUTION.md`).

## 9. Stage 2 status

**Stage 2 synthetic data generation is implemented and its saved output is verified against the
simulated seed dataset** (default strategy `zone_hierarchical`, generated 30 November 2026). The
optional CTGAN comparison has been postponed (not run). "Verified" refers to the approved fidelity criteria
relative to the SIMULATED seed — it is not a validation against real geological data.

## 10. Stage 2 verification (30 November 2026)

**Environment:** separate venv `mn-stage2` — Python 3.11.9, SDV 1.11.0, CTGAN 0.9.1, PyTorch
2.2.2+cpu, NumPy 1.26.4, pandas 2.2.2 (`pip check`: no broken requirements). The main environment
was unchanged (96 packages identical before/after).

### 10.1 Test results

| Suite | Environment | Passed | Failed | Skipped |
|---|---|---|---|---|
| `test_stage2_synthetic.py` (55) | mn-stage2 | **55** | 0 | 0 |
| `test_stage2_hierarchical.py` (38) | mn-stage2 | **38** | 0 | 0 |
| `test_stage2_zone_conditional.py` (31) | mn-stage2 | 30 | **1** | 0 |
| Complete suite (Stages 1, 2, 4, 5, 6 — before the real-data upgrade) | main | 247 | 0 | 38 |
| Complete suite incl. real-data integration (30 Nov 2026) | main | **339** | 0 | 38 |

Main-environment breakdown: Stage 1 25 passed; Stage 2 main suite 19 passed / 36 skipped (SDV not
installed there); the two Stage 2 strategy files skipped as modules; Stage 4 48; Stage 5 68;
Stage 6 87. The single failure is `test_boundary_mass_at_most_2pct` for the **`zone_conditional`
comparison strategy** (2.2 % > 2 %); that strategy is kept only for comparison and is not the
default. Stage 4's three `TEST-*.json` reports were restored from backup after the run; all output
and data checksums were unchanged.

### 10.2 Acceptance criteria — saved `zone_hierarchical` dataset

| Criterion (approved threshold) | single | zone_conditional | **zone_hierarchical** |
|---|---|---|---|
| Zone counts exact | ✗ | ✓ | **✓** |
| Zone mean grade within 3 SE (5/5) | 4/5 | 5/5 | **5/5** |
| Top / middle-two / bottom-two zones match | ✗ | ✓ | **✓** |
| Zone-ranking Spearman ≥ 0.8 | 0.000 | 1.000 | **1.000** |
| High-grade share within ±0.12 | 0.498 | 0.089 | **0.000** |
| Coordinates inside zone box = 100 % | 18.8 % | 100 % | **100 %** |
| No value outside zone ranges | ✗ | ✓ | **✓** |
| **Boundary mass ≤ 2 %** | 14.2 % | 2.2 % ✗ | **1.6 %** |
| Grade share in empty gap ≤ 1 % | 12.0 % | 22.4 % | **0.0 %** |
| Grade KS ≤ 0.122 | 0.122 | 0.178 | **0.044** |
| corr(grade, prospectivity) within ±0.10 of 0.720 | 0.633 | 0.553 | **0.742** |
| Within-cluster corr(grade, iron) ≤ −0.8 | −0.28/−0.16 | −0.19/−0.16 | **−0.97/−0.98** |
| Rock magnetic / prospectivity means within 3 SE | 0/7, 2/7 | 0/7, 3/7 | **7/7, 7/7** |
| corr(high-magnetic rock group, magnetic) ≥ 0.7 | 0.007 | 0.135 | **0.803** |
| Geological Agent zone ranking matches | ✗ | ✓ | **✓** |

Other measures (zone_hierarchical): SDV overall quality 92.7 % (Column Shapes 94.5 %, Column Pair
Trends 90.9 %); 3/11 numeric columns with KS p < 0.05; per-zone high-grade cluster counts exactly
equal to the original (114/29/58/69/14); prospectivity high-minus-low 14.90 (original 14.75).

### 10.3 Reproducibility and downstream checks

- Retraining from scratch and reloading the saved model both reproduce the saved CSV byte-for-byte
  (digest `7cd67536046b746b`, excluding the `generated_at` timestamp) in two fresh processes with
  different hash seeds; `reset_sampling()` restores the first sample.
- Data Validation Agent on the synthetic CSV: valid, quality 100 %, no warnings or violations.
- Stage 4 orchestrator on the synthetic CSV: SUCCESS, all six agents OK, top zone Bastar_Craton.
- Stage 5 Decision Engine on the synthetic CSV: 0 PRIORITY / 223 PROMISING / 277 LOW_PRIORITY
  (original 0/216/284); sensitivity robustness MODERATE (minimum top-10 overlap 7); human-review and
  no-drilling safeguards intact. Nothing was saved by these checks.

### 10.4 Informational limitations and warnings (no threshold)

- Ferruginous Quartzite magnetic mean +15.6 nT (within its 22.3 nT tolerance) and Metasediment
  +17.0 nT; Metasediment magnetic SD 75.2 vs 62.4 — caused by trimming at each zone's lower magnetic
  limit and small groups.
- Rejection-sampling acceptance 42–50 % (exact cluster quotas); no quota errors.
- Exact Stage 1 artefacts (iron/depth rank correlation 1.0; grade exactly linear in iron within each
  cluster) are approximated (within-cluster grade–iron correlation −0.97/−0.98).
- Warnings: SDV advises saving metadata to JSON; Matplotlib lacks the "⚠" glyph in Arial (plot
  titles); one tight-layout warning on the quality-summary plot; pyparsing deprecation notices from
  Matplotlib 3.9 in the test runs.

## Upgrade (30 November 2026): real-data integration tests

New file `tests/test_real_integration.py` — **74 tests, all passing**:

| Area | Tests |
|---|---|
| Modes (dispatch, inference, invalid mode) | 3 |
| Bharveli adapter (15 targets, provenance SHA-256, exact TGT_001 values, area cross-check, bbox, duplicates, 6 invalid-feature cases, missing values, unusable/missing file) | 18 |
| Six-agent real-mode contracts + dependency failures + agent without real mode | 10 |
| Backward compatibility (simulated outputs byte-identical with explicit mode; status contract unchanged) | 5 |
| Orchestration (real run, no simulated fields, provenance fix, synthetic label, bad team dir, unknown mode, retry, persistent failure not hidden, separate report folder, team data unmodified) | 10 |
| Real Decision Engine (weights, gating, reproducible Monte-Carlo, re-normalisation, scenarios/sensitivity, rejects simulated input) | 7 |
| Human review of real targets | 1 |
| Synthetic validation report (17/17 criteria, schema, memorisation detector) | 3 |
| Dashboard pages and interactions (new pages, real tabs, review form, trace mode switch, full app) | 17 |

**Results (exact):** Main environment, full suite: **339 passed, 38 skipped (SDV-dependent), 0 failed**. Stage 2 venv (`mn-stage2`): **123 passed, 1 failed** — the known `zone_conditional` boundary-mass test (2.2 % vs strict 2 %, non-default comparison strategy; threshold not relaxed).

**Visual verification:** browser screenshots were **not** possible in this environment (the Chrome extension was
not connected). All 16 pages were rendered headlessly with Streamlit AppTest (0 exceptions) and the server
health check passed. A manual checklist is in `VIVA_PREPARATION/DEMONSTRATION_SCRIPT.md`.
