# Viva Questions and Answers (60)

Short, accurate answers. Numbers come from the actual runs documented in `docs/final_documentation/reports/`.

## A. Project and problem

1. **What problem does your project solve?**
   It helps prioritise where to explore for manganese and explains why, using satellite-derived targets and
   AI agents, while showing what is unknown. India imported about 62 % of its manganese-ore supply in FY 2022-23
   (official IBM data), so domestic exploration matters.

2. **What exactly is your contribution?**
   The Agentic AI part (six agents, orchestrator, Decision Engine, human review, dashboard integration) and the
   Generative AI part (synthetic data generation and its validation). The satellite model that produced the
   Bharveli targets was built by my teammates.

3. **Did your system discover manganese?**
   No. It ranks model-predicted targets and recommends what to investigate next. Discovery needs field sampling,
   assays and drilling.

4. **What are the three data modes?**
   REAL_BHARVELI (15 real team targets), SIMULATED (Stage 1, 500 rows), SYNTHETIC (Stage 2, 500 generated rows).
   They are labelled in every page and never mixed in a run.

5. **Why do you still use simulated data?**
   The real data has no grade, tonnage or production, so the resource and supply-risk logic can only be
   demonstrated end to end on simulated data. It is always labelled SIMULATED.

6. **Where is Bharveli?**
   Near the MOIL Bharveli/Balaghat manganese mine in Balaghat district, Madhya Pradesh. The study area is 5 km
   around the mapped mine working (about 21.80–21.90 N, 80.18–80.28 E).

## B. Agentic AI

7. **What is an agent in your project?**
   A Python class with one responsibility, a standard input dict and a standard `AgentResult` output (status,
   outputs, errors, warnings, timing). All inherit from `BaseAgent`.

8. **Name the six agents.**
   Data Validation, Geological Analysis, Resource Assessment, Production Risk Assessment, Exploration Decision,
   Recommendation and Explanation.

9. **Why agents instead of one program?**
   Separation of concerns, independent testing, parallel execution, failure isolation, clear audit trail, and
   reuse of the same agents across data modes.

10. **Are your agents LLM-based?**
    No. They are deterministic rule-based / statistical agents. This makes every decision reproducible and
    auditable, which is essential for exploration decisions.

11. **How do agents communicate?**
    Through the orchestrator: each agent's `outputs` dict is placed in the next agent's input dict (shared
    context / blackboard pattern). Agents never call each other directly.

12. **What does the orchestrator do?**
    Loads data (via the adapter in real mode), runs Agent 1 first, Agents 2–4 in parallel threads, then 5 and 6;
    records status, timing, attempts, dependencies, provenance and an audit log; saves reports.

13. **What happens if the Data Validation Agent fails?**
    It is critical: the orchestrator halts the pipeline with status FAILED, and no ranking is produced.

14. **What happens if the Geological Analysis Agent fails in real mode?**
    The orchestrator retries once if the error was unexpected. If it still fails, Agent 5 refuses to rank
    ("Dependency not met"), Agent 6 also fails, and the overall status is not SUCCESS. Tested.

15. **Why retry only unexpected errors?**
    Deliberate errors (e.g. missing dependency) will fail again identically; retrying them wastes time and could
    hide the cause. Transient exceptions may succeed on retry. Attempts are recorded.

16. **How do you switch an agent between simulated and real mode?**
    `BaseAgent._dispatch()` reads `data_mode`: SIMULATED/SYNTHETIC → original `_run()`; REAL_BHARVELI →
    additive `_run_real()`.

17. **How do you prove you did not break the simulated agents?**
    Regression tests compare simulated outputs with and without the mode argument — byte-identical — and all
    original Stage 1/4/5/6 tests still pass.

18. **What does PARTIAL status mean?**
    The agent ran correctly but some evidence does not exist (e.g. no drilling data), so it reports it as
    unavailable instead of producing a number. Resource and Production Risk are PARTIAL in real mode.

19. **What is the audit log?**
    One entry per agent: name, status, timestamp, duration, input summary, output summary and errors — shown on
    the Agent Execution Trace page and saved in the JSON report.

20. **Which agents process real Bharveli data?**
    All six, through their `_run_real()` methods. Agents 3 and 4 correctly report that target-level resource and
    production evidence does not exist.

## C. Real data and the adapter

21. **What does the adapter validate?**
    FeatureCollection structure, unique non-empty target IDs, score in [0, 1], valid closed polygons with finite
    WGS84 coordinates, optional-field presence, ranges, study-area bbox and polygon area vs area_ha.

22. **What happens to an invalid target?**
    ERROR → excluded and listed; WARNING → kept and flagged. Missing values stay empty — never filled.

23. **How did you check the area values?**
    I recomputed each polygon area from its coordinates (local equirectangular projection, shoelace formula).
    All 15 agree with the team's area_ha within 0.12 %.

24. **How do you track provenance?**
    SHA-256 of the GeoJSON, path, size, modification time, model and dataset versions, adapter version and load
    time are stored in every real report. A test confirms the team files are unchanged after a run.

25. **What is the data quality score of the real data and why not 100?**
    90/100. The only penalty is the team's failed QC check: no GSI geology/fault map, so structure is a DEM proxy.

## D. Decision Engine and uncertainty

26. **How are real targets ranked?**
    Weighted sum: prospectivity 0.35, geologic setting 0.20, surface analogue 0.20, certainty (1 − uncertainty)
    0.10, brownfield proximity 0.10, evidence completeness 0.05.

27. **Why these weights?**
    The team's main model score carries most weight; the two independent sub-scores share equal weight; certainty
    and proximity add confidence information. They are documented design choices, and scenarios plus sensitivity
    tests show how the ranking responds.

28. **Why does distance to the mine matter so much in your ranking?**
    The team scores are almost equal (0.930–0.942), so proximity is the main differentiator. This is a deliberate
    brownfield preference (near a known deposit = same mineralised setting). I state it openly; the
    geology_focus scenario reduces it.

29. **How do you handle missing criteria?**
    The missing criterion's weight is removed and the others re-normalised, and the target is flagged; nothing is
    imputed.

30. **What is the Monte-Carlo analysis?**
    2,000 seeded draws where each prospectivity score varies as Normal(score, uncertainty); the ranking is
    recomputed each time, giving each target's median rank and 5–95 % rank interval.

31. **What did it show?**
    The top five targets are interchangeable (all can reach rank 1), but Tier 3 targets never enter the top five.

32. **Is "top-5 frequency" a probability of manganese?**
    No. It is rank stability under the model's stated uncertainty.

33. **What is the sensitivity analysis?**
    Each weight changed by ±20 % (others re-normalised); the minimum Spearman correlation with the baseline
    ranking was 0.99, so the ranking is robust to weight changes.

34. **Does the Decision Engine authorise drilling?**
    Never. Every target has `review_required = True`, `drilling_authorised = False` and
    `reserve_status = NOT_A_RESERVE`; the database also forbids drilling authorisation.

35. **How do the simulated and real Decision Engines differ?**
    The simulated (Stage 5) engine uses grade, tonnage, confidence and supply risk; the real engine uses only
    evidence that exists in the real data and adds Monte-Carlo rank stability.

## E. SHAP and explainability

36. **What is SHAP?**
    SHapley Additive exPlanations: it splits a model's prediction into additive contributions of each feature,
    based on Shapley values from game theory.

37. **Who computed the SHAP values?**
    The team's prospectivity model; they are stored in the GeoJSON (top 5 positive and top 3 negative per
    target). My Geological Analysis Agent interprets and aggregates them.

38. **Can you say "lineament density contributes 1.9 %"?**
    No. SHAP values are in the model's output units, not percentages or probabilities. I say "contribution of
    +1.916 to the model output".

39. **What did the SHAP analysis show?**
    Structural features (DEM lineament densities) carry 62 % of total |SHAP|; the most frequent driver is
    `ene_lineament_density`. Terrain position (`tpi_m`) is a common negative driver.

40. **What is a limitation of this SHAP analysis?**
    Only top drivers are stored, so importance covers reported drivers only; and "structure" is derived from
    elevation data, not mapped faults.

## F. Resource and production risk

41. **Why doesn't the Resource Agent estimate tonnage for Bharveli?**
    Tonnage needs volume (drilling), grade (assays) and density. None exist for the targets, so estimating would
    be fabrication. It reports UNAVAILABLE and publishes a drilling data contract for the future.

42. **Then why does it show MOIL mine reserves?**
    As clearly labelled official context for the existing mine (IBM, 1 Apr 2024: 13,577,198 t reserves) — not an
    estimate for any target.

43. **What does the Production Risk Agent do in real mode?**
    Target-level risk is NOT APPLICABLE (no production). It computes national import dependence from official
    data: 60 %, 61 %, 72 %, 62 % for FY 2019-20 to 2022-23 → HIGH.

44. **How is import dependence defined?**
    imports / (production + imports − exports) for the same fiscal year.

## G. Generative AI

45. **What model generates the synthetic data?**
    SDV GaussianCopula with our zone_hierarchical strategy (one copula per geological zone with pooled grade
    clusters and rock effects).

46. **Explain a Gaussian copula simply.**
    Model each column's shape separately, then model how columns move together using a correlation matrix in
    "normal space"; sample correlated normals and transform them back.

47. **Why not a GAN (CTGAN)?**
    500 rows is too small for stable GAN training; GaussianCopula is faster, seeded and interpretable. CTGAN
    comparison is documented as future work.

48. **How did you validate synthetic data?**
    17 acceptance criteria (17/17 pass), SDV quality 92.66, schema checks (0 violations), KS and Wasserstein
    tests, correlation differences, zone comparison (Spearman 1.0) and a memorisation check.

49. **Did any test show differences?**
    Yes: tonnage, production and demand distributions differ detectably (KS p < 0.05, max KS 0.128). I report
    this rather than hide it.

50. **How do you know the model did not copy the training rows?**
    0 exact copies, and the median distance to the closest real record is 1.02 × the typical distance between
    real records themselves.

51. **Is synthetic data real geology?**
    No. It is generated from a simulated seed; similarity proves statistical fidelity, not geological validity.

52. **How is generation reproducible?**
    Fixed seeds (project 42, SDV sampling 73251), recorded library versions, and SHA-256 fingerprints of the
    outputs.

## H. Human review, testing, limitations

53. **How does human review work?**
    A reviewer selects a target, sees the agent recommendation, evidence, uncertainty and missing fields, then
    records approve / reject / request further investigation with a comment. Every decision is time-stamped and
    kept in an append-only history.

54. **What does "approve" mean?**
    Approved for investigation planning only — not drilling authorisation.

55. **How many tests are there and what do they cover?**
    Main environment: 339 passed, 38 skipped (need SDV). They cover data, agents in both modes, orchestration,
    Decision Engines, review, synthetic validation and every dashboard page. In the SDV environment the Stage 2
    suites give 123 passed and 1 known failure (the non-default strategy's strict 2 % boundary test).

56. **Why is there a failing test, and why didn't you change the threshold?**
    It belongs to the alternative `zone_conditional` strategy (2.2 % boundary mass vs 2 % limit). Relaxing the
    threshold to make it pass would be dishonest; the default strategy passes all its tests.

57. **How did you test the dashboard?**
    Streamlit `AppTest` renders every page headlessly, clicks buttons, changes selections and submits review
    forms; a live server health check also passed. Screenshots were not automated in this environment.

58. **Biggest limitation of the real results?**
    The team model generalises weakly (AUC 0.93 on its test split but 0.31 on an India check set) and its
    confidence is "low", so targets are hypotheses only.

59. **What would you do next?**
    Get GSI geology vectors, field geochemistry and ground geophysics on Tier-1 targets; spatially blocked
    model validation; ingest drilling data through the Resource Agent's data contract; load the team's
    de-duplicated predictions.

60. **If the examiner says "your ranking is just distance to the mine" — reply?**
    Partly true by design, and disclosed: with near-equal team scores, proximity separates targets. The
    composite still uses the sub-scores and certainty, the weights are adjustable, and the Monte-Carlo shows
    the top five are statistically tied — which is exactly why the system recommends field verification and
    human review, not drilling.
