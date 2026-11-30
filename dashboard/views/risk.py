"""6. Production Risk Analysis — Production Risk Agent + Stage 5 risk report."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components import charts
from dashboard.components.theme import RISK_COLORS
from dashboard.components.widgets import chart, page_header, require_analysis, source_caption
from dashboard.services.report_service import location_frame, step_outputs
from dashboard.state import get_bundle

LEVELS = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
GROUP_METRICS = {"total_production_kt_yr": "Production (kt/yr)", "total_demand_kt_yr": "Demand (kt/yr)",
                 "total_supply_gap_kt_yr": "Supply gap (kt/yr)"}


def _render_simulated() -> None:
    bundle = get_bundle()
    page_header("Analysis", "Production Risk Analysis",
                "Predicted production versus expected demand, supply gaps and risk categories.",
                badges=[("SIMULATED PRODUCTION & DEMAND", "warn")])
    if not require_analysis(bundle):
        return
    source_caption(bundle)
    risk = step_outputs(bundle.pipeline_result, "step2_risk")
    lr = location_frame(bundle.pipeline_result, "step2_risk", "location_risks")
    if lr.empty:
        st.error("Production Risk Agent outputs are not available for this run.")
        return
    rr = (bundle.decision_report or {}).get("production_risk_report", {})

    with st.container(border=True):
        c = st.columns(3)
        zones = c[0].multiselect("Geological zone", sorted(lr["geological_zone"].unique()), key="risk_zone")
        levels = c[1].multiselect("Risk level", LEVELS, key="risk_level")
        position = c[2].selectbox("Supply position", ["All", "Shortage only", "Surplus only"], key="risk_pos")
    f = lr
    if zones:
        f = f[f["geological_zone"].isin(zones)]
    if levels:
        f = f[f["risk_level"].isin(levels)]
    if position == "Shortage only":
        f = f[f["supply_gap_kt_yr"] > 0]
    elif position == "Surplus only":
        f = f[f["supply_surplus_kt_yr"] > 0]
    st.caption(f"{len(f):,} of {len(lr):,} locations shown.")

    c = st.columns(5)
    prod, dem = f["predicted_production_kt_yr"].sum(), f["expected_demand_kt_yr"].sum()
    c[0].metric("Predicted production", f"{prod:,.0f} kt/yr")
    c[1].metric("Expected demand", f"{dem:,.0f} kt/yr")
    c[2].metric("Coverage", f"{prod / dem * 100:.1f} %" if dem else "n/a")
    c[3].metric("Shortage (gap)", f"{f['supply_gap_kt_yr'].sum():,.0f} kt/yr", delta=f"{(f['supply_gap_kt_yr'] > 0).sum()} locations",
                delta_color="off")
    c[4].metric("Surplus", f"{f['supply_surplus_kt_yr'].sum():,.0f} kt/yr", delta=f"{(f['supply_surplus_kt_yr'] > 0).sum()} locations",
                delta_color="off")

    t_pd, t_cat, t_zone, t_stage, t_interp = st.tabs(
        ["Production vs demand", "Risk categories", "Zone comparison", "Stage comparison", "How risk is used"])

    with t_pd:
        chart(charts.scatter(f, "expected_demand_kt_yr", "predicted_production_kt_yr", color="risk_level",
                             hover=["geological_zone", "exploration_stage", "supply_gap_kt_yr"], diagonal=True,
                             title="Predicted production vs expected demand (points below the line = shortage)"),
              key="risk_pd")
        net = f.assign(net_position_kt_yr=f["supply_surplus_kt_yr"] - f["supply_gap_kt_yr"])
        chart(charts.histogram(net, "net_position_kt_yr", color="risk_level", nbins=50,
                               title="Net supply position (surplus + / shortage −, kt/yr)", vline=0, vline_label="balance"),
              key="risk_net")

    with t_cat:
        a, b = st.columns(2)
        with a:
            chart(charts.donut(f["risk_level"].value_counts().to_dict(), "Risk level (gap-based, agent)", RISK_COLORS), key="risk_donut")
        with b:
            chart(charts.histogram(f, "risk_score", color="risk_level", title="Agent composite risk score"), key="risk_score_hist")
        st.caption("Agent levels by supply gap: CRITICAL > 500, HIGH > 200, MEDIUM > 50 kt/yr, else LOW.")
        ds = rr.get("decomposition_summary")
        if ds:
            c = st.columns(3)
            c[0].metric("Mean supply-shortage points", ds["mean_supply_shortage_points"])
            c[1].metric("Mean operational/data-risk points", ds["mean_operational_data_risk_points"])
            c[2].metric("Locations with shortage", ds["locations_with_supply_shortage"])
        st.dataframe(f.sort_values("supply_gap_kt_yr", ascending=False), hide_index=True)

    with t_zone:
        groups = rr.get("by_zone", {})
        if not groups:
            st.info("Stage 5 zone breakdown not available.")
        else:
            chart(charts.grouped_metric_bars(groups, GROUP_METRICS, "Production, demand and gap by zone"), key="risk_zone_bars")
            chart(charts.stacked_counts(groups, "risk_level_counts", LEVELS, RISK_COLORS, "Risk levels by zone"), key="risk_zone_lv")
            st.dataframe(pd.DataFrame(groups).T.drop(columns=["risk_level_counts"]))

    with t_stage:
        groups = rr.get("by_exploration_stage", {})
        if not groups:
            st.info("Stage 5 stage breakdown not available.")
        else:
            chart(charts.grouped_metric_bars(groups, GROUP_METRICS, "Production, demand and gap by exploration stage"), key="risk_stage_bars")
            chart(charts.stacked_counts(groups, "risk_level_counts", LEVELS, RISK_COLORS, "Risk levels by stage"), key="risk_stage_lv")
            st.dataframe(pd.DataFrame(groups).T.drop(columns=["risk_level_counts"]))

    with t_interp:
        interp = rr.get("interpretation", {})
        if interp:
            for k, v in interp.items():
                st.markdown(f"**{k.replace('_', ' ').capitalize()}:** {v}")
        hot = rr.get("high_priority_high_risk_targets", [])
        st.markdown(f"**High-scoring targets carrying CRITICAL/HIGH supply risk:** {len(hot)}")
        if hot:
            st.dataframe(pd.DataFrame(hot), hide_index=True)
        flag = risk.get("supply_risk_flag_analysis", {})
        if flag.get("available"):
            st.caption(f"supply_risk_flag consistency: {flag['consistent_rows']}/{flag['total_records']} rows consistent "
                       f"({flag['flag_pct_at_risk']}% flagged at risk).")


def render() -> None:
    """Mode tabs: the original simulated view (unchanged) first, then the REAL Bharveli view."""
    from dashboard.views.real_pages import real_risk_section
    t_sim, t_real = st.tabs(["SIMULATED portfolio", "REAL Bharveli — official supply context"])
    with t_sim:
        _render_simulated()
    with t_real:
        real_risk_section()
