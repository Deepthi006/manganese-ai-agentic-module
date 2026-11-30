"""5. Resource Assessment — Resource Assessment Agent + Stage 5 uncertainty."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from agents.resource_assessment_agent import GRADE_ECONOMIC_HIGH

from dashboard.components import charts
from dashboard.components.theme import CATEGORY_COLORS
from dashboard.components.widgets import chart, page_header, require_analysis, source_caption
from dashboard.services.report_service import location_frame, step_outputs, uncertainty_frame
from dashboard.state import get_bundle


def _render_simulated() -> None:
    bundle = get_bundle()
    page_header("Analysis", "Resource Assessment",
                "Grade, tonnage, contained manganese, resource categories and uncertainty ranges.",
                badges=[("SIMULATED · NOT JORC-COMPLIANT", "warn")])
    if not require_analysis(bundle):
        return
    source_caption(bundle)
    res = step_outputs(bundle.pipeline_result, "step2_resource")
    la = location_frame(bundle.pipeline_result, "step2_resource", "location_assessments")
    if la.empty:
        st.error("Resource Assessment Agent outputs are not available for this run.")
        return
    dr = bundle.decision_report or {}
    unc = uncertainty_frame(dr)
    if not unc.empty:
        la = la.merge(unc[["location_id", "uncertainty_class", "contained_mn_low_Mt", "contained_mn_high_Mt",
                           "tonnage_low_Mt", "tonnage_high_Mt"]], on="location_id", how="left")

    with st.container(border=True):
        c = st.columns(3)
        zones = c[0].multiselect("Geological zone", sorted(la["geological_zone"].unique()), key="res_zone")
        cats = c[1].multiselect("Resource category", ["Measured", "Indicated", "Inferred"], key="res_cat")
        stages = c[2].multiselect("Exploration stage", sorted(la["exploration_stage"].unique()), key="res_stage")
    f = la
    if zones:
        f = f[f["geological_zone"].isin(zones)]
    if cats:
        f = f[f["resource_category"].isin(cats)]
    if stages:
        f = f[f["exploration_stage"].isin(stages)]
    st.caption(f"{len(f):,} of {len(la):,} locations shown.")

    ps = res.get("portfolio_summary", {})
    c = st.columns(5)
    c[0].metric("Contained Mn (filtered)", f"{f['contained_mn_Mt'].sum():,.1f} Mt",
                help=f"Portfolio total from agent: {ps.get('total_contained_mn_Mt', 0):,.1f} Mt")
    c[1].metric("Estimated tonnage", f"{f['estimated_tonnage_Mt'].sum():,.1f} Mt")
    c[2].metric("Confidence-adjusted tonnage", f"{f['adjusted_tonnage_Mt'].sum():,.1f} Mt")
    c[3].metric("Mean Mn grade", f"{f['manganese_grade_pct'].mean():.2f} %")
    c[4].metric("Economic prospects", int(f["economic_potential"].sum()),
                help=f"Agent rule: grade ≥ {GRADE_ECONOMIC_HIGH:.0f}%, tonnage > 0.1 Mt, uncertainty < 60%.")

    t_grade, t_cmn, t_cat, t_unc = st.tabs(["Grade & tonnage", "Contained manganese", "Categories & confidence", "Uncertainty ranges"])

    with t_grade:
        a, b = st.columns(2)
        with a:
            chart(charts.histogram(f, "manganese_grade_pct", color="resource_category", title="Mn grade distribution (%)",
                                   vline=GRADE_ECONOMIC_HIGH, vline_label=f"economic ≥{GRADE_ECONOMIC_HIGH:.0f}%"), key="res_grade")
        with b:
            chart(charts.histogram(f, "estimated_tonnage_Mt", color="resource_category", nbins=40,
                                   title="Estimated tonnage distribution (Mt)"), key="res_ton")
        if f["manganese_grade_pct"].max() < GRADE_ECONOMIC_HIGH:
            st.caption(f"No location reaches the {GRADE_ECONOMIC_HIGH:.0f}% economic-grade line "
                       f"(max {f['manganese_grade_pct'].max():.2f}%).")

    with t_cmn:
        top = f.sort_values("contained_mn_Mt", ascending=False).head(15)
        chart(charts.bar(top.iloc[::-1], "contained_mn_Mt", "location_id", color="resource_category", orientation="h",
                         title="Top 15 locations by contained Mn (Mt)"), key="res_top")
        chart(charts.scatter(f, "estimated_tonnage_Mt", "manganese_grade_pct", color="resource_category",
                             size="contained_mn_Mt", hover=["geological_zone", "exploration_stage"], log_x=True,
                             title="Grade vs tonnage (bubble = contained Mn)"), key="res_scatter")

    with t_cat:
        a, b = st.columns(2)
        with a:
            chart(charts.donut(f["resource_category"].value_counts().to_dict(), "Resource categories", CATEGORY_COLORS), key="res_cat_donut")
        with b:
            conf = f.groupby("exploration_stage", as_index=False)["confidence_factor"].first().sort_values("confidence_factor")
            chart(charts.bar(conf, "exploration_stage", "confidence_factor", text="confidence_factor",
                             title="Stage confidence factor (agent)"), key="res_conf")
        st.caption("Categories are the agent's JORC-inspired simulated labels: Measured < 20%, Indicated 20–45%, "
                   "Inferred ≥ 45% uncertainty.")

    with t_unc:
        if unc.empty:
            st.warning("Stage 5 uncertainty assessment not available.")
        else:
            cats_df = pd.DataFrame(dr["resource_uncertainty"]["by_resource_category"]).T.reset_index().rename(columns={"index": "category"})
            p = dr["resource_uncertainty"]["portfolio"]
            c = st.columns(3)
            c[0].metric("Portfolio contained Mn — low", f"{p['total_contained_mn_low_Mt']:,.1f} Mt")
            c[1].metric("Base", f"{p['total_contained_mn_Mt']:,.1f} Mt")
            c[2].metric("High", f"{p['total_contained_mn_high_Mt']:,.1f} Mt")
            chart(charts.range_bars(cats_df, "category", "contained_mn_low_Mt", "contained_mn_Mt", "contained_mn_high_Mt",
                                    title="Contained Mn low / base / high by category (Mt)", color_col="category"), key="res_range")
            st.caption(dr["resource_uncertainty"]["method"])
            fu = f.dropna(subset=["uncertainty_class"])
            chart(charts.donut(fu["uncertainty_class"].value_counts().to_dict(), "Uncertainty classes (filtered)"), key="res_unc_cls")
            st.dataframe(fu[["location_id", "geological_zone", "resource_category", "resource_uncertainty_pct",
                             "uncertainty_class", "contained_mn_low_Mt", "contained_mn_Mt", "contained_mn_high_Mt",
                             "tonnage_low_Mt", "estimated_tonnage_Mt", "tonnage_high_Mt"]]
                         .sort_values("contained_mn_Mt", ascending=False), hide_index=True)


def render() -> None:
    """Mode tabs: the original simulated view (unchanged) first, then the REAL Bharveli view."""
    from dashboard.views.real_pages import real_resource_section
    t_sim, t_real = st.tabs(["SIMULATED portfolio", "REAL Bharveli targets"])
    with t_sim:
        _render_simulated()
    with t_real:
        real_resource_section()
