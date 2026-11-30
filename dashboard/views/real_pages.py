"""
Real-mode pages and sections (REAL BHARVELI DATA from the six agents + real Decision Engine),
the Agent Execution Trace, Synthetic Data Quality and Data Quality & Provenance pages.
Every number shown here comes from an executed agent / engine output or a saved report.
"""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from dashboard.components import charts
from dashboard.components.theme import badge
from dashboard.components.widgets import chart, page_header
from dashboard.services import BASE_DIR
from dashboard.services.real_service import build_markdown_report, ranked_frame, rescore, trace_frame
from dashboard.services.review_service import (APPROVE, DECISION_MEANING, NEEDS_MORE_EVIDENCE, REJECT,
                                               ReviewError)
from dashboard.state import get_bundle, get_real_bundle, review_store

REAL = ("REAL BHARVELI DATA", "real")
SIM = ("SIMULATED DATA", "sim")
SYN = ("SYNTHETIC (GENERATED) DATA", "info")
NOT_PROB = ("Prospectivity and composite scores are relative, uncalibrated evidence scores — NOT probabilities of "
            "manganese. Targets are hypotheses, NOT confirmed reserves.")
VALIDATION_JSON = BASE_DIR / "outputs" / "stage2_validation" / "synthetic_validation_report.json"
VALIDATION_MD = BASE_DIR / "outputs" / "stage2_validation" / "synthetic_validation_report.md"
STAGE2_PLOTS = BASE_DIR / "outputs" / "stage2_plots"


def _real():
    """The session's real bundle, or None after showing the error."""
    b = get_real_bundle()
    if b is None or b.pipeline_result is None:
        st.error("The real Bharveli analysis could not be run.")
        return None
    if not b.ok:
        st.error("The real Bharveli analysis did not complete: " + "; ".join(b.errors or ["unknown error"]))
        return None
    return b


def _run_caption(b) -> None:
    pr = b.pipeline_result
    st.caption(f"Agent run `{b.run_id}` · status **{pr.get('status')}** · {b.source} · scenario `{b.scenario}` · "
               f"source SHA-256 `{(pr.get('provenance') or {}).get('source_sha256', '')[:16]}…`")


def explain_box(title: str, what: str, colours: str, marks: str, source: str, observed_vs_model: str) -> None:
    """Standard explanation shown under every map (and the main charts)."""
    with st.expander(f"How to read: {title}", expanded=False):
        st.markdown(f"**What it shows.** {what}\n\n**Colours / legend.** {colours}\n\n"
                    f"**Markers & shapes.** {marks}\n\n**Data source.** {source}\n\n"
                    f"**Observation vs model output.** {observed_vs_model}")


def _decision(b):
    scen = st.session_state.get("real_scenario", b.scenario)
    if scen == b.scenario:
        return b.decision_report
    key = f"_real_de_{scen}"
    if key not in st.session_state or st.session_state[key].get("stage4_run_id") != b.run_id:
        st.session_state[key] = rescore(b, scen)
    return st.session_state[key]


def _scenario_picker(b, key: str) -> None:
    from decision_engine.real_mode import SCENARIOS
    opts = list(SCENARIOS)
    cur = st.session_state.get("real_scenario", b.scenario)
    sel = st.selectbox("Decision Engine weight scenario", opts, index=opts.index(cur), key=key,
                       help="Documented weight sets in decision_engine/real_mode.py. Changing them re-ranks the "
                            "same agent outputs; it never changes the data.")
    st.session_state["real_scenario"] = sel


# ---------------------------------------------------------------------------
# Page 3 — Target Ranking
# ---------------------------------------------------------------------------
def render_ranking() -> None:
    page_header("Bharveli Exploration", "Target Ranking",
                "Agent 5 (Exploration Decision) ranking refined by the real-mode Decision Engine: weighted supported "
                "evidence, Monte-Carlo rank stability and weight sensitivity.",
                badges=[REAL, ("NOT CONFIRMED RESERVES", "bad"), ("HUMAN REVIEW REQUIRED", "warn")])
    b = _real()
    if b is None:
        return
    _run_caption(b)
    _scenario_picker(b, "rk_scenario")
    de = _decision(b)
    R = ranked_frame(de)
    st.info(NOT_PROB)
    top = R.iloc[0]
    c = st.columns(5)
    c[0].metric("Targets ranked", len(R))
    c[1].metric("Top target", top.target_id)
    c[2].metric("Top composite score", f"{top.composite_score:.4f}")
    c[3].metric("Tier 1 follow-up", int((R.decision_tier == "TIER_1_FOLLOW_UP").sum()))
    c[4].metric("Rank-uncertain targets", int(R.rank_uncertain.sum()),
                help="5–95 % Monte-Carlo rank interval spans 5 or more places.")

    t1, t2, t3, t4 = st.tabs(["Composite score breakdown", "Rank stability (uncertainty)", "Sensitivity", "Table & method"])
    with t1:
        chart(charts.contribution_stack(R, "Composite decision score by criterion (weighted contributions)"), key="rk_stack")
        explain_box("composite score breakdown",
                    "Each bar is one real target; its length is the composite decision score, split into the weighted "
                    "contribution of each criterion. The segments add up exactly to the composite score.",
                    "One colour per criterion (legend below the chart).",
                    "Bars sorted with the highest composite at the top.",
                    "Team GeoJSON values (score, sub-scores, uncertainty, distance) → Agent 5 / Decision Engine weights.",
                    "Inputs are team MODEL outputs (not field observations). The weights are a documented design "
                    "choice. Because team prospectivity scores are nearly equal, the ranking is separated mainly by "
                    "distance to the known working (brownfield preference) and the two sub-scores.")
    with t2:
        chart(charts.rank_interval_chart(R, "Rank under the team model's stated uncertainty (Monte-Carlo)"), key="rk_mc")
        st.caption(de["uncertainty"]["method"] + ". " + de["uncertainty"]["interpretation"])
        explain_box("rank stability",
                    "For each target the bar shows the range of ranks (5th–95th percentile) it obtains when the "
                    "prospectivity score is re-sampled within its stated uncertainty; the diamond is the median rank.",
                    "Bar colour = decision tier (teal Tier 1, amber Tier 2, grey Tier 3); orange diamond = median rank.",
                    "Rank 1 is on the left (best).",
                    "Team uncertainty values → seeded Monte-Carlo in decision_engine/real_mode.py.",
                    "This is rank stability, NOT a probability that manganese is present.")
    with t3:
        S = pd.DataFrame(de["sensitivity"])
        st.dataframe(S, hide_index=True)
        st.caption(f"Each weight changed by ±20 % (others re-normalised). Minimum Spearman correlation with the baseline "
                   f"ranking: {S.spearman_vs_baseline.min():.4f}. Agreement with Agent 5: "
                   f"{de['summary']['agreement_with_agent5']}.")
    with t4:
        st.dataframe(R.drop(columns=[c for c in R.columns if c.startswith("contrib_")]), hide_index=True)
        st.markdown("**Criteria**")
        st.dataframe(pd.DataFrame([{"criterion": k, "weight": de["weights"][k], "meaning": v}
                                   for k, v in de["criteria_explained"].items()]), hide_index=True)
        st.markdown("**Tier rules:** " + "; ".join(f"`{k}` — {v}" for k, v in de["tier_rules"].items()))
        st.markdown("**Evidence never used (unavailable):** " + ", ".join(de["evidence_not_used"]))


# ---------------------------------------------------------------------------
# Page 4 — Individual Target Analysis
# ---------------------------------------------------------------------------
def render_target() -> None:
    page_header("Bharveli Exploration", "Individual Target Analysis",
                "What each of the six agents concluded about one real target.",
                badges=[REAL, ("NOT CONFIRMED RESERVES", "bad"), ("HUMAN REVIEW REQUIRED", "warn")])
    b = _real()
    if b is None:
        return
    _run_caption(b)
    de = _decision(b)
    R = ranked_frame(de)
    ids = R.target_id.tolist()
    tid = st.selectbox("Target", ids, key="ta_target",
                       format_func=lambda i: f"#{int(R.loc[R.target_id == i, 'rank'].iloc[0])} · {i}")
    t = next(x for x in de["ranked_targets"] if x["target_id"] == tid)
    val, geo = b.outputs("step1_validation"), b.outputs("step2_geological")
    res, risk = b.outputs("step2_resource"), b.outputs("step2_risk")
    rec = b.outputs("step4_recommendation")
    src = next(x for x in val.get("validated_targets", []) if x["target_id"] == tid)
    g = next((x for x in geo.get("target_analyses", []) if x["target_id"] == tid), {})
    r = next((x for x in rec.get("target_recommendations", []) if x["target_id"] == tid), {})
    status = review_store().status_for([tid])[tid]

    st.markdown(badge(t["decision_tier"], "real") + badge(f"review: {status}", "warn")
                + badge("drilling authorised: NO", "bad") + badge(t["reserve_status"], "muted"), unsafe_allow_html=True)
    c = st.columns(6)
    c[0].metric("Rank", f"{t['rank']} / {len(R)}")
    c[1].metric("Composite score", f"{t['composite_score']:.4f}")
    c[2].metric("Prospectivity (team)", f"{src['score']:.4f}", help=NOT_PROB)
    c[3].metric("Uncertainty", f"{src['uncertainty']:.4f}")
    c[4].metric("Area", f"{src['area_ha']:g} ha")
    c[5].metric("To known working", f"{src['dist_to_known_working_m']:,.0f} m")

    a1, a2, a3, a4, a5, a6 = st.tabs(["1 Validation", "2 Geology & SHAP", "3 Resource", "4 Production risk",
                                      "5 Decision", "6 Recommendation"])
    with a1:
        st.write(f"Included after validation (adapter + Data Validation Agent). Missing optional fields: "
                 f"{src.get('missing_fields') or 'none'}. Polygon area check: geometry {src.get('geometry_area_ha')} ha vs "
                 f"reported {src['area_ha']} ha (relative difference {src.get('area_consistency_rel_diff')}).")
        st.json({"source_reference": src.get("source_reference"), "centroid_lon_lat": [src["centroid_lon"], src["centroid_lat"]],
                 "model_version": src.get("model_version"), "model_confidence": src.get("model_confidence")}, expanded=False)
    with a2:
        st.markdown(g.get("explanation", "—"))
        drivers = pd.DataFrame(src.get("shap_drivers") or [], columns=["feature", "shap", "modality", "direction"])
        chart(charts.shap_bar(drivers, f"{tid} — SHAP feature contributions (team model)"), key="ta_shap")
        st.caption(geo.get("shap_note", ""))
        if g.get("modality_net_shap"):
            st.write("Net SHAP by sensing modality: " + ", ".join(f"{k} {v:+.3f}" for k, v in g["modality_net_shap"].items()))
    with a3:
        ra = next((x for x in res.get("location_assessments", []) if x["target_id"] == tid), {})
        st.warning(f"Grade: **{ra.get('grade_status')}** · Tonnage: **{ra.get('tonnage_status')}** · Category: "
                   f"**{ra.get('resource_category')}** — {ra.get('reason')}")
        st.caption(f"Surface footprint {ra.get('surface_footprint_ha')} ha — {ra.get('footprint_note')}")
    with a4:
        tr = next((x for x in risk.get("target_level_risk", []) if x["target_id"] == tid), {})
        st.info(f"Target-level production risk: **{tr.get('risk_level')}** — {tr.get('reason')}")
        st.caption(risk.get("interpretation") or "")
    with a5:
        st.dataframe(pd.DataFrame([{"criterion": k, "value": t["criteria"].get(k), "weight": de["weights"][k],
                                    "contribution": t["contributions"].get(k)} for k in de["weights"]]), hide_index=True)
        m = t["rank_stability"]
        st.write(f"Monte-Carlo: median rank {m['median_rank']}, 5–95 % interval {m['rank_p05']}–{m['rank_p95']}, "
                 f"top-5 in {m['top5_frequency']:.0%} of draws ({'rank uncertain' if t['rank_uncertain'] else 'rank stable'}).")
        st.write("Missing evidence: " + ", ".join(t["missing_evidence"]))
    with a6:
        st.markdown(f"**{r.get('recommendation', '—')}**")
        if r.get("additional_actions"):
            st.write("Additional actions: " + ", ".join(r["additional_actions"]))
        for e in r.get("supporting_evidence", []):
            st.write(f"- {e}")
        for cau in r.get("cautions", []):
            st.write(f"- ⚠ {cau}")
        st.caption(f"Review status: {r.get('review_status')} · drilling_authorised: {r.get('drilling_authorised')}")

    st.subheader("Location")
    T = b.dataset.frame.assign(rank=lambda d: d.target_id.map(dict(zip(R.target_id, R["rank"]))))
    ctx = (b.dataset.context or {})
    chart(charts.target_map(T, b.dataset.polygons, ctx.get("known_workings"), selected=tid,
                            title=f"{tid} within the Bharveli study area"), key="ta_map")
    explain_box("target location map",
                "The 15 real target polygons in the Bharveli study area (Balaghat, Madhya Pradesh) with the selected "
                "target highlighted.",
                "Teal = high, amber = medium, grey = low team priority; orange = selected target; orange outline = "
                "known MOIL working.",
                f"Polygons = target outlines; dots = centroids (selected centroid {src['centroid_lat']:.5f} N, "
                f"{src['centroid_lon']:.5f} E). Hover a dot for its values.",
                "incoming_team_data/processed/vectors/prospectivity_targets.geojson; OSM way 101272720 for the working.",
                "The MOIL working outline is an observed, mapped feature. Target polygons and scores are MODEL "
                "predictions from satellite data — not observed mineralisation.")


# ---------------------------------------------------------------------------
# Page 6 — Agent Execution Trace
# ---------------------------------------------------------------------------
def render_trace() -> None:
    page_header("Agentic AI", "Agent Execution Trace",
                "Timeline, dependencies, inputs and outputs of every agent in the latest runs.")
    which = st.radio("Run", ["REAL_BHARVELI", "SIMULATED"], horizontal=True, key="tr_mode")
    if which == "REAL_BHARVELI":
        b = _real()
        if b is None:
            return
        pr, label = b.pipeline_result, REAL
        st.markdown(badge(*label), unsafe_allow_html=True)
        _run_caption(b)
        log = b.run_log
    else:
        sb = get_bundle()
        if sb is None or sb.pipeline_result is None:
            st.info("No simulated analysis available. Run it from the Agentic AI Control Centre.")
            return
        pr, label = sb.pipeline_result, SIM
        st.markdown(badge(*label), unsafe_allow_html=True)
        st.caption(f"Run `{sb.run_id}` · {sb.source}")
        log = sb.run_log
    tr = trace_frame(pr)
    c = st.columns(4)
    c[0].metric("Pipeline status", pr.get("status"))
    c[1].metric("Agents executed", len(tr))
    c[2].metric("Total duration", f"{pr.get('duration_s') or 0:.3f} s")
    c[3].metric("Retries used", int((tr.attempts - 1).clip(lower=0).sum()) if not tr.empty else 0)
    chart(charts.execution_gantt(tr, "Agent execution timeline"), key="tr_gantt")
    st.caption("Bar colour: teal SUCCESS, amber PARTIAL (evidence unavailable, reported honestly), red FAILED. Agents "
               "2–4 overlap because they run in parallel threads after validation.")
    deps = pr.get("step_dependencies") or {}
    if deps:
        dot = ["digraph G { rankdir=LR; bgcolor=transparent; node [shape=box style=filled fontname=Helvetica "
               "fontcolor=white color=\"#2A3547\"]; edge [color=\"#F28C28\"];"]
        status = {k: (v or {}).get("status") for k, v in (pr.get("pipeline_steps") or {}).items()}
        col = {"SUCCESS": "#1f6f66", "PARTIAL": "#8a7421", "FAILED": "#8b2a2d"}
        for k in deps:
            dot.append(f'"{k}" [fillcolor="{col.get(status.get(k), "#3b4556")}" label="{k}\\n{status.get(k, "NOT_RUN")}"];')
        for k, ds in deps.items():
            for d in ds:
                dot.append(f'"{d}" -> "{k}";')
        dot.append("DE [label=\"Decision Engine\" fillcolor=\"#3b4556\"]; HR [label=\"Human Review\\n(mandatory)\" "
                   "fillcolor=\"#3b4556\"]; step4_recommendation -> DE -> HR; }")
        st.markdown("**Declared step dependencies**")
        st.graphviz_chart("\n".join(dot))
    if not tr.empty:
        st.dataframe(tr.drop(columns=["end"]), hide_index=True)
    st.markdown("**Execution context**")
    st.json(pr.get("execution_context") or {}, expanded=False)
    for key, s in (pr.get("pipeline_steps") or {}).items():
        with st.expander(f"{key} — {s.get('agent_name')} — {s.get('status')}"):
            if s.get("warnings"):
                st.warning("\n".join(map(str, s["warnings"])))
            if s.get("errors"):
                st.error("\n".join(str(e).splitlines()[0] for e in s["errors"]))
            st.write("Input summary:", s.get("input_summary"))
            st.write("Output keys:", sorted((s.get("outputs") or {}).keys()))
    st.markdown("**Audit log**")
    st.dataframe(pd.DataFrame([{k: (json.dumps(v, default=str) if isinstance(v, (dict, list)) else v)
                                for k, v in e.items()} for e in pr.get("audit_log", [])]), hide_index=True)
    if log:
        with st.expander(f"Execution log ({len(log)} lines)"):
            st.code("\n".join(log), language="text")


# ---------------------------------------------------------------------------
# Page 8 — Synthetic Data Quality
# ---------------------------------------------------------------------------
def _load_validation():
    try:
        return json.loads(VALIDATION_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def render_synthetic_quality() -> None:
    page_header("Generative AI", "Synthetic Data Quality",
                "Independent validation of the saved Stage 2 synthetic dataset against its simulated seed.",
                badges=[SYN, ("GENERATED — NOT GEOLOGICAL OBSERVATIONS", "warn")])
    r = _load_validation()
    if r is None:
        st.info("No validation report yet. Create it with `python generative_ai/validation_report.py`.")
        return
    st.warning(r["disclaimer"])
    sc, mem, cor, zc = r["schema_and_constraints"], r["memorisation"], r["correlations"], r["zone_comparison"]
    c = st.columns(6)
    c[0].metric("Acceptance criteria", f"{r['acceptance_criteria']['passed']}/{r['acceptance_criteria']['total']}")
    c[1].metric("SDV quality score", r["sdv_overall_quality_score"])
    c[2].metric("Schema violations", sc["total_violations"])
    c[3].metric("Median KS", r["distribution_summary"]["median_ks"])
    c[4].metric("Exact seed copies", mem["exact_copies"])
    c[5].metric("DCR / seed-NN ratio", mem["dcr_to_seed_nn_ratio"])
    st.caption(f"Report generated {r['generated_at']} · synthetic CSV SHA-256 "
               f"`{r['reproducibility']['synthetic_csv_sha256'][:16]}…` · strategy `{r['reproducibility']['strategy']}` · "
               f"seeds {r['reproducibility']['project_random_seed']} / {r['reproducibility']['sdv_sampling_seed']}")
    t1, t2, t3, t4, t5 = st.tabs(["Distributions", "Correlations", "Zone-wise", "Memorisation & schema", "Stage 2 plots"])
    with t1:
        chart(charts.ks_bar(r["distribution_tests"], "Distribution difference per column (KS statistic)"), key="sq_ks")
        st.caption("Teal = no detectable difference (KS p ≥ 0.05); amber = difference detectable at n = 500: "
                   + (", ".join(r["distribution_summary"]["columns_ks_p_below_0_05"]) or "none") + ".")
        st.dataframe(pd.DataFrame(r["distribution_tests"]), hide_index=True)
    with t2:
        chart(charts.correlation_diff_heatmap(cor["seed_matrix"], cor["synthetic_matrix"],
                                              "Correlation difference (synthetic − seed)"), key="sq_corr")
        st.caption(f"Mean |Δr| {cor['mean_abs_diff']}, max |Δr| {cor['max_abs_diff']}. Red = weaker/negative shift, "
                   "teal = stronger/positive shift, dark = unchanged.")
        st.dataframe(pd.DataFrame(cor["largest_changes"]), hide_index=True)
    with t3:
        var = st.selectbox("Variable", ["manganese_grade_pct", "prospectivity_score", "estimated_tonnage_Mt",
                                        "magnetic_intensity_nT"], key="sq_var")
        chart(charts.zone_compare_bar(zc["zones"], var, f"Zone-wise mean {var}: seed vs synthetic"), key="sq_zone")
        st.caption(f"Zone ranking by mean grade, Spearman seed vs synthetic: {zc['zone_grade_rank_spearman']}.")
        st.dataframe(pd.DataFrame(zc["zones"]), hide_index=True)
    with t4:
        st.write(mem["interpretation"])
        st.json(mem, expanded=False)
        st.write(f"All rows labelled SYNTHETIC: **{sc['all_rows_labelled_synthetic']}** · duplicate IDs: "
                 f"{sc['duplicate_location_ids']} · missing required columns: {sc['missing_required_columns'] or 'none'}")
        st.info(r["real_vs_synthetic"])
    with t5:
        pngs = sorted(STAGE2_PLOTS.glob("*.png"))
        if not pngs:
            st.info("No Stage 2 plots found.")
        for p in pngs:
            st.image(str(p), caption=p.name)


# ---------------------------------------------------------------------------
# Page 13 — Data Quality & Provenance
# ---------------------------------------------------------------------------
def render_provenance() -> None:
    page_header("Governance", "Data Quality & Provenance",
                "Where every dataset comes from, how it was validated, and what evidence is missing.")
    st.markdown("**Data modes — kept separate in every run**")
    st.dataframe(pd.DataFrame([
        {"mode": "REAL_BHARVELI", "label": "REAL BHARVELI DATA", "source": "Team GeoJSON (Sentinel-1/2, Copernicus DEM model)",
         "used by": "Bharveli pages; six agents in real mode; real Decision Engine", "contains grade/tonnage/production": "NO"},
        {"mode": "SIMULATED", "label": "SIMULATED DATA", "source": "data/simulated (Stage 1 generator, seed 42)",
         "used by": "Portfolio pages; six agents in simulated mode; Stage 5 Decision Engine", "contains grade/tonnage/production": "yes (simulated)"},
        {"mode": "SYNTHETIC", "label": "SYNTHETIC (GENERATED) DATA", "source": "data/synthetic (Stage 2 GaussianCopula)",
         "used by": "Generative AI pages; optional upload in Dataset Management", "contains grade/tonnage/production": "yes (generated)"},
    ]), hide_index=True)
    b = _real()
    if b is None:
        return
    ds, val = b.dataset, b.outputs("step1_validation")
    st.subheader("Real Bharveli data")
    c = st.columns(4)
    c[0].metric("Quality score (Agent 1)", val.get("quality_score"))
    c[1].metric("Targets valid / excluded", f"{len(ds.targets)} / {len(ds.excluded)}")
    c[2].metric("Adapter issues (E / W)", f"{ds.issue_counts()['ERROR']} / {ds.issue_counts()['WARNING']}")
    c[3].metric("Team QC", (val.get("team_qc") or {}).get("overall"))
    st.caption("Quality score method: " + str(val.get("quality_score_method")))
    l, r = st.columns(2)
    with l:
        st.markdown("**Evidence availability**")
        st.dataframe(pd.DataFrame([{"evidence": k, "status": v} for k, v in (val.get("evidence_availability") or {}).items()]),
                     hide_index=True)
    with r:
        st.markdown("**Field completeness (%)**")
        st.dataframe(pd.DataFrame([{"field": k, "complete_pct": v} for k, v in (val.get("field_completeness_pct") or {}).items()]),
                     hide_index=True)
        st.markdown("**Team QC checks**")
        st.dataframe(pd.DataFrame([{"check": k, "status": v} for k, v in (ds.context.get("team_qc_checks") or {}).items()]),
                     hide_index=True, height=250)
    st.markdown("**Adapter validation issues**")
    if ds.issues:
        st.dataframe(pd.DataFrame(ds.issues), hide_index=True)
    else:
        st.success("No ERROR or WARNING issues: all geometry, range, duplicate and consistency checks passed "
                   "(polygon areas recomputed from coordinates agree with area_ha within 0.2 %).")
    st.markdown("**Provenance record**")
    st.json(ds.provenance, expanded=False)
    st.markdown("**Known data gaps (team manifest)**")
    for gap in ds.context.get("known_gaps", []):
        st.write(f"- {gap}")
    st.markdown("**Unavailable evidence (never fabricated)**")
    for k, v in (val.get("unavailable_evidence") or {}).items():
        st.write(f"- `{k}` — {v}")


# ---------------------------------------------------------------------------
# Real sections embedded in existing pages
# ---------------------------------------------------------------------------
def real_resource_section() -> None:
    st.markdown(badge(*REAL), unsafe_allow_html=True)
    b = _real()
    if b is None:
        return
    res = b.outputs("step2_resource")
    st.subheader("Resource Assessment Agent — real Bharveli targets")
    st.warning(f"Status **{res.get('assessment_status')}** — {res.get('disclaimer')}")
    st.dataframe(pd.DataFrame(res.get("location_assessments", [])).drop(columns=["required_for_estimation"], errors="ignore"),
                 hide_index=True)
    off = res.get("official_reference_context")
    if off:
        st.markdown("**Official context (real, but NOT about the targets)**")
        st.caption(off["label"])
        c = st.columns(3)
        c[0].metric("MOIL Balaghat reserves (1 Apr 2024)", f"{off['reserves_t_2024_04_01']:,} t")
        c[1].metric("MOIL Balaghat resources (1 Apr 2024)", f"{off['resources_t_2024_04_01']:,} t")
        c[2].metric("Lease area", f"{off['lease_area_ha']} ha")
        st.caption(f"Source: {off['source']}")
    fd = res.get("future_drilling_integration") or {}
    with st.expander("Future drilling-data integration (data contract)"):
        st.json(fd.get("data_contract", {}))
        st.write(" → ".join(fd.get("workflow", [])))
        st.caption(fd.get("note", ""))


def real_risk_section() -> None:
    st.markdown(badge(*REAL), unsafe_allow_html=True)
    b = _real()
    if b is None:
        return
    risk = b.outputs("step2_risk")
    st.subheader("Production Risk Agent — real mode")
    st.info("Target-level production risk is **NOT APPLICABLE** for all real targets (undeveloped, no production). "
            "Simulated production data are **not used** in this mode.")
    ctx = risk.get("national_supply_context")
    if not ctx:
        st.warning("Official production panel not available.")
        return
    st.caption(ctx["label"])
    c = st.columns(3)
    c[0].metric("Latest import dependence", f"{ctx['latest_import_dependence']:.0%}")
    c[1].metric("Supply dependence level", ctx["supply_dependence_level"])
    c[2].metric("MOIL production CAGR", f"{ctx['moil_production_cagr']:.1%}" if ctx.get("moil_production_cagr") else "—")
    chart(charts.official_series_chart(ctx, "India manganese ore: official production, imports and import dependence"),
          key="rr_official")
    st.caption(f"{risk.get('interpretation')} Definition: {ctx['import_dependence_definition']}; thresholds "
               f"{ctx['supply_dependence_thresholds']}.")
    with st.expander("MOIL production and management targets (targets are plans, not actuals)"):
        st.json({"moil_production_t": ctx["moil_production_t"], "moil_targets_t": ctx["moil_targets_t"],
                 "balaghat_mine_rom_t": ctx["balaghat_mine_rom_t"]})


def real_decision_section() -> None:
    st.markdown(badge(*REAL), unsafe_allow_html=True)
    b = _real()
    if b is None:
        return
    _scenario_picker(b, "dr_scenario")
    de = _decision(b)
    R = ranked_frame(de)
    st.info(de["safety_statement"])
    chart(charts.contribution_stack(R, "Real-mode composite score by criterion"), key="dr_stack")
    chart(charts.rank_interval_chart(R, "Rank stability under model uncertainty"), key="dr_mc")
    st.dataframe(R[["rank", "target_id", "decision_tier", "composite_score", "median_mc_rank", "rank_p05", "rank_p95",
                    "top5_frequency", "recommended_action", "review_status"]], hide_index=True)


def real_review_section() -> None:
    st.markdown(badge(*REAL) + badge("HUMAN REVIEW MANDATORY", "warn"), unsafe_allow_html=True)
    b = _real()
    if b is None:
        return
    de, rec = b.decision_report, b.outputs("step4_recommendation")
    store = review_store()
    ids = [t["target_id"] for t in de["ranked_targets"]]
    summary = store.summary(ids)
    c = st.columns(4)
    for i, (k, v) in enumerate(summary.items()):
        c[i].metric(k.replace("_", " ").title(), v)
    tid = st.selectbox("Bharveli target", ids, key="rr_target")
    t = next(x for x in de["ranked_targets"] if x["target_id"] == tid)
    r = next((x for x in rec.get("target_recommendations", []) if x["target_id"] == tid), {})
    st.markdown(f"**Agent recommendation:** {r.get('recommendation', '—')}")
    l, rr = st.columns(2)
    with l:
        st.markdown("**Supporting evidence**")
        for e in r.get("supporting_evidence", []):
            st.write(f"- {e}")
    with rr:
        st.markdown("**Uncertainty & missing evidence**")
        m = t["rank_stability"]
        st.write(f"- Model uncertainty ±{t['uncertainty']:.4f}; Monte-Carlo rank {m['rank_p05']}–{m['rank_p95']}")
        for cau in r.get("cautions", []):
            st.write(f"- {cau}")
        st.write("- Missing: " + ", ".join(t["missing_evidence"]))
    st.markdown(f"Current status: {badge(store.status_for([tid])[tid])}", unsafe_allow_html=True)
    labels = {APPROVE: "Approve for investigation planning (NOT drilling)", REJECT: "Reject",
              NEEDS_MORE_EVIDENCE: "Request further investigation"}
    with st.form("rr_form", clear_on_submit=True):
        reviewer = st.text_input("Reviewer name", key="rr_reviewer")
        decision = st.radio("Decision", list(labels), format_func=labels.get, index=None, key="rr_decision")
        comment = st.text_area("Comment (required for reject / further investigation)", key="rr_comment")
        sub = st.form_submit_button("Record review decision")
    if sub:
        if decision is None:
            st.error("Select a decision — nothing is recorded by default.")
        else:
            try:
                row = store.record(tid, decision, reviewer, comment, stage4_run_id=b.run_id,
                                   strategic_priority_score=t["composite_score"], final_tier=t["decision_tier"])
                st.success(f"Recorded {row['decision']} for {tid} at {row['recorded_at']} UTC. "
                           f"{DECISION_MEANING[decision]} drilling_authorised = False.")
            except ReviewError as exc:
                st.error(str(exc))
    st.markdown("**Audit history for this target**")
    h = store.history(tid)
    st.dataframe(h, hide_index=True) if not h.empty else st.caption("No decisions recorded yet (PENDING_HUMAN_REVIEW).")


def real_reports_section() -> None:
    st.markdown(badge(*REAL) + badge(*SYN), unsafe_allow_html=True)
    b = _real()
    if b is None:
        return
    rid = b.run_id
    md = build_markdown_report(b)
    c = st.columns(2)
    with c[0]:
        st.download_button("Real Bharveli analysis report (Markdown)", md.encode("utf-8"),
                           f"real_analysis_report_{rid}.md", "text/markdown", key="rd_md", icon=":material/description:")
        st.download_button("Real orchestration result (JSON)",
                           json.dumps(b.pipeline_result, indent=2, default=str).encode("utf-8"),
                           f"real_orchestration_report_{rid}.json", "application/json", key="rd_orch",
                           icon=":material/download:")
        st.download_button("Real Decision Engine report (JSON)",
                           json.dumps(b.decision_report, indent=2, default=str).encode("utf-8"),
                           f"real_decision_report_{rid}.json", "application/json", key="rd_de", icon=":material/download:")
        st.download_button("Ranked Bharveli targets (CSV)", ranked_frame(b.decision_report).to_csv(index=False).encode("utf-8"),
                           f"real_ranked_targets_{rid}.csv", "text/csv", key="rd_csv", icon=":material/table_chart:")
    with c[1]:
        if VALIDATION_MD.exists():
            st.download_button("Synthetic validation report (Markdown)", VALIDATION_MD.read_bytes(),
                               VALIDATION_MD.name, "text/markdown", key="rd_syn_md", icon=":material/description:")
            st.download_button("Synthetic validation report (JSON)", VALIDATION_JSON.read_bytes(),
                               VALIDATION_JSON.name, "application/json", key="rd_syn_json", icon=":material/download:")
        hist = review_store().history()
        st.download_button("Human review audit history (CSV)", hist.to_csv(index=False).encode("utf-8"),
                           "human_review_history.csv", "text/csv", key="rd_hist", icon=":material/history:")
    if st.button("Save real reports to outputs/real_bharveli/", key="rd_save"):
        from dashboard.services.real_service import save_real_outputs
        paths = save_real_outputs(b)
        b.report_paths = paths
        st.success("Saved: " + ", ".join(f"`{p}`" for p in paths.values()))
    with st.expander("Preview: real analysis report"):
        st.markdown(md)
