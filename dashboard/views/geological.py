"""4. Geological Analysis — Geological Analysis Agent outputs."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from agents.geological_analysis_agent import HIGH_GRADE, HIGH_PROSPECTIVITY, MED_PROSPECTIVITY

from dashboard.components import charts
from dashboard.components.widgets import chart, page_header, require_analysis, source_caption
from dashboard.services.report_service import step_outputs
from dashboard.state import get_bundle

INDICATORS = ["manganese_grade_pct", "iron_content_pct", "magnetic_intensity_nT",
              "prospectivity_score", "depth_to_ore_m", "estimated_tonnage_Mt"]


def location_filters(df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    with st.container(border=True):
        c = st.columns(3)
        zones = c[0].multiselect("Geological zone", sorted(df["geological_zone"].unique()), key=f"{prefix}_zone")
        stages = c[1].multiselect("Exploration stage", sorted(df["exploration_stage"].unique()), key=f"{prefix}_stage")
        rocks = c[2].multiselect("Rock type", sorted(df["rock_type"].unique()), key=f"{prefix}_rock")
    out = df
    if zones:
        out = out[out["geological_zone"].isin(zones)]
    if stages:
        out = out[out["exploration_stage"].isin(stages)]
    if rocks:
        out = out[out["rock_type"].isin(rocks)]
    st.caption(f"{len(out):,} of {len(df):,} locations match the filters.")
    return out


def render() -> None:
    bundle = get_bundle()
    page_header("Analysis", "Geological Analysis",
                "Zone statistics, geological indicators, prospectivity and anomalies from the Geological Analysis Agent.")
    if not require_analysis(bundle):
        return
    source_caption(bundle)
    geo_step = bundle.pipeline_result["pipeline_steps"].get("step2_geological", {})
    if geo_step.get("status") not in ("SUCCESS", "PARTIAL"):
        st.error(f"Geological Analysis Agent status: {geo_step.get('status')} — {geo_step.get('errors')}")
        return
    geo = step_outputs(bundle.pipeline_result, "step2_geological")
    df = bundle.dataset.copy()
    for col in INDICATORS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    st.info(geo.get("overall_geological_summary", ""))
    fdf = location_filters(df, "geo")

    t_form, t_ind, t_prosp, t_rock, t_anom = st.tabs(
        ["Formations", "Geological indicators", "Prospectivity", "Rock types", "Evidence & anomalies"])

    with t_form:
        zr = pd.DataFrame(geo.get("zone_ranking", []))
        a, b = st.columns([2, 3])
        with a:
            chart(charts.bar(zr.iloc[::-1], "geological_score", "zone", orientation="h", text="geological_score",
                             title="Zone composite geological score (agent)"), key="geo_zone_rank")
            st.caption("Agent formula: 40% mean Mn grade, 30% mean prospectivity, 20% high-grade share, 10% magnetic.")
        with b:
            zs = pd.DataFrame(geo.get("zone_statistics", {})).T.reset_index().rename(columns={"index": "zone"})
            st.dataframe(zs, hide_index=True)
        chart(charts.location_map(fdf, color="geological_zone", size="prospectivity_score",
                                  hover=["rock_type", "manganese_grade_pct", "prospectivity_score"],
                                  title="Filtered locations by formation"), key="geo_map")

    with t_ind:
        avail = [c for c in INDICATORS if c in fdf.columns]
        c = st.columns(3)
        x = c[0].selectbox("X indicator", avail, index=avail.index("magnetic_intensity_nT") if "magnetic_intensity_nT" in avail else 0)
        y = c[1].selectbox("Y indicator", avail, index=0)
        col = c[2].selectbox("Colour", ["geological_zone", "rock_type", "exploration_stage"])
        chart(charts.scatter(fdf, x, y, color=col, hover=["geological_zone", "rock_type"],
                             title=f"{y} vs {x}"), key="geo_scatter")
        ind = st.selectbox("Indicator by zone", avail, key="geo_box_ind")
        chart(charts.box(fdf, "geological_zone", ind, title=f"{ind} by geological zone"), key="geo_box")

    with t_prosp:
        fig = charts.histogram(fdf, "prospectivity_score", color="geological_zone", nbins=35,
                               title="Prospectivity score distribution",
                               vline=HIGH_PROSPECTIVITY, vline_label=f"high ≥{HIGH_PROSPECTIVITY:.0f}")
        fig.add_vline(x=MED_PROSPECTIVITY, line_dash="dot", line_color="#8C97A8",
                      annotation_text=f"medium ≥{MED_PROSPECTIVITY:.0f}")
        chart(fig, key="geo_prosp_hist")
        hpz = geo.get("high_prospectivity_zones", [])
        st.write(f"**High-prospectivity zones (mean ≥ {HIGH_PROSPECTIVITY:.0f}):** "
                 f"{', '.join(hpz) if hpz else 'none — no zone mean reaches the agent threshold.'}")

    with t_rock:
        rs = pd.DataFrame(geo.get("rock_type_summary", {})).T.reset_index().rename(columns={"index": "rock_type"})
        rs = rs.sort_values("mn_potential_rank")
        a, b = st.columns(2)
        with a:
            chart(charts.bar(rs, "rock_type", "count", title="Records per host rock", text="count"), key="geo_rock_count")
        with b:
            chart(charts.bar(rs, "rock_type", "mean_mn_grade_pct", title="Mean Mn grade by host rock (%)"), key="geo_rock_grade")
        st.dataframe(rs, hide_index=True)
        st.caption("mn_potential_rank: agent's Mn-hosting potential ranking (1 = highest).")

    with t_anom:
        gd = geo.get("grade_distribution", {})
        c = st.columns(4)
        c[0].metric(f"High grade (≥{HIGH_GRADE:.0f}%)", gd.get("high_grade_count", 0))
        c[1].metric("Medium grade", gd.get("medium_grade_count", 0))
        c[2].metric("Low grade", gd.get("low_grade_count", 0))
        c[3].metric("Max grade", f"{gd.get('max_grade_pct', 0):.2f} %")
        anomalies = geo.get("anomalous_records", [])
        st.markdown("**Anomalous records**")
        if anomalies:
            st.warning(f"{len(anomalies)} record(s) flagged by the agent (Mn > 60%, Fe > 50% with Mn > 40%, or prospectivity > 95).")
            st.dataframe(df[df["location_id"].isin(anomalies)], hide_index=True)
        else:
            st.success("The Geological Analysis Agent flagged no anomalous records "
                       "(rules: Mn > 60%, Fe > 50% with Mn > 40%, prospectivity > 95).")
