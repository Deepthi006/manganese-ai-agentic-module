"""1. Overview Dashboard."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components import charts
from dashboard.components.theme import RISK_COLORS, TIER_COLORS
from dashboard.components.widgets import chart, page_header, require_analysis, safety_notice, source_caption
from dashboard.services.report_service import location_frame, ranked_frame, step_outputs
from dashboard.services.review_service import PENDING
from dashboard.state import get_bundle, review_store


def _render_simulated() -> None:
    bundle = get_bundle()
    page_header("Overview", "Exploration Portfolio Overview",
                "Key indicators from the active dataset, the six Stage 3 agents and the Stage 5 Decision Engine.",
                badges=[("SIMULATED DATA", "info")] if bundle and "SIMULATED" in bundle.dataset_label else None)
    if not require_analysis(bundle):
        return
    source_caption(bundle)

    df = bundle.dataset
    pr = bundle.pipeline_result
    dr = bundle.decision_report or {}
    val = step_outputs(pr, "step1_validation")
    risk = step_outputs(pr, "step2_risk")
    tiers = dr.get("summary", {}).get("tier_counts", {})

    # ── KPI rows ────────────────────────────────────────────────────────
    c = st.columns(4)
    c[0].metric("Exploration locations", f"{len(df):,}")
    c[1].metric("Average Mn grade", f"{pd.to_numeric(df['manganese_grade_pct'], errors='coerce').mean():.2f} %")
    c[2].metric("Average prospectivity", f"{pd.to_numeric(df['prospectivity_score'], errors='coerce').mean():.1f} / 100")
    c[3].metric("Total estimated tonnage", f"{pd.to_numeric(df['estimated_tonnage_Mt'], errors='coerce').sum():,.1f} Mt",
                help="Million metric tonnes of ore (simulated estimate).")

    ranked_ids = [t["location_id"] for t in dr.get("ranked_targets", [])]
    pending = review_store().summary(ranked_ids).get(PENDING, 0) if ranked_ids else len(df)
    c = st.columns(4)
    c[0].metric("High-priority locations", tiers.get("PRIORITY", 0),
                help="Stage 5 tier PRIORITY (strategic priority ≥ threshold). "
                     f"PROMISING: {tiers.get('PROMISING', 0)}.")
    c[1].metric("Awaiting human review", f"{pending:,}",
                help=f"Every target requires review. Engine-flagged REVIEW_REQUIRED: {tiers.get('REVIEW_REQUIRED', 0)}.")
    c[2].metric("Validation status", "PASSED" if val.get("is_valid") else "FAILED",
                delta=f"Quality {val.get('quality_score', 'N/A')} %", delta_color="off")
    summary = risk.get("risk_summary", {})
    c[3].metric("Portfolio coverage", f"{summary.get('portfolio_coverage_pct', 0):.1f} %",
                help="Total predicted production ÷ total expected demand (Production Risk Agent).")

    # ── Production shortage / surplus ───────────────────────────────────
    st.subheader("Production shortage / surplus")
    lr = location_frame(pr, "step2_risk", "location_risks")
    if not lr.empty:
        short = lr[lr["supply_gap_kt_yr"] > 0]
        surplus = lr[lr["supply_surplus_kt_yr"] > 0]
        c = st.columns(4)
        c[0].metric("Total production", f"{summary.get('total_production_kt_yr', 0):,.0f} kt/yr")
        c[1].metric("Total demand", f"{summary.get('total_demand_kt_yr', 0):,.0f} kt/yr")
        c[2].metric("Shortage locations", f"{len(short)}", delta=f"−{short['supply_gap_kt_yr'].sum():,.0f} kt/yr gap",
                    delta_color="inverse")
        c[3].metric("Surplus locations", f"{len(surplus)}", delta=f"+{surplus['supply_surplus_kt_yr'].sum():,.0f} kt/yr",
                    delta_color="normal")

    # ── Map + charts ────────────────────────────────────────────────────
    st.subheader("Geographical distribution")
    ranked = ranked_frame(dr)
    map_df = df.merge(ranked[["location_id", "final_tier", "strategic_priority_score", "risk_level"]],
                      on="location_id", how="left") if not ranked.empty else df
    color_by = st.segmented_control("Colour map by", ["geological_zone", "final_tier", "risk_level"],
                                    default="geological_zone", key="ov_map_color") or "geological_zone"
    chart(charts.location_map(map_df, color=color_by, size="estimated_tonnage_Mt",
                              hover=["geological_zone", "manganese_grade_pct", "strategic_priority_score", "risk_level"]),
          key="ov_map")

    a, b, c3 = st.columns(3)
    with a:
        chart(charts.donut(tiers, "Stage 5 decision tiers", TIER_COLORS), key="ov_tiers")
    with b:
        chart(charts.donut(risk.get("risk_level_counts", {}), "Production risk levels", RISK_COLORS), key="ov_risk")
    with c3:
        zr = pd.DataFrame(step_outputs(pr, "step2_geological").get("zone_ranking", []))
        chart(charts.bar(zr, "geological_score", "zone", orientation="h", title="Zone geological score",
                         text="geological_score"), key="ov_zones")
    safety_notice()


def _project_block() -> None:
    from dashboard.state import get_real_bundle
    page_header("Overview", "Project Overview",
                "Multimodal AI-based manganese exploration, resource estimation and supply-risk assessment — "
                "Agentic AI (six agents + orchestrator + Decision Engine) and Generative AI (synthetic data).")
    c = st.columns(3)
    c[0].markdown('<div class="mx-card"><span class="mx-badge mx-real">REAL BHARVELI DATA</span><br>'
                  '15 satellite-derived exploration targets from the team model (Balaghat, MP). Used by the six '
                  'agents in REAL_BHARVELI mode. No grade, tonnage or production exists in this data.</div>',
                  unsafe_allow_html=True)
    c[1].markdown('<div class="mx-card"><span class="mx-badge mx-sim">SIMULATED DATA</span><br>'
                  '500 simulated locations (Stage 1) with grade, tonnage and production fields, used to demonstrate '
                  'the full agent pipeline and Stage 5 Decision Engine. Not real measurements.</div>',
                  unsafe_allow_html=True)
    c[2].markdown('<div class="mx-card"><span class="mx-badge mx-info">SYNTHETIC (GENERATED) DATA</span><br>'
                  '500 records generated by the Stage 2 zone_hierarchical GaussianCopula from the simulated seed; '
                  'validated statistically. Not geological observations.</div>', unsafe_allow_html=True)
    rb = get_real_bundle()
    if rb is not None and rb.ok:
        de = rb.decision_report
        k = st.columns(5)
        k[0].metric("Real targets analysed", de["summary"]["n_targets"])
        k[1].metric("Agent pipeline (real)", rb.pipeline_result["status"])
        k[2].metric("Top real target", de["summary"]["top_target"])
        k[3].metric("Tier-1 follow-up targets", de["summary"]["tier_counts"].get("TIER_1_FOLLOW_UP", 0))
        k[4].metric("Drilling authorised", "Never")
    st.divider()


def render() -> None:
    _project_block()
    _render_simulated()
