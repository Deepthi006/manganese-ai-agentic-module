"""8. Exploration Decision Engine — Stage 5 DecisionEngine results."""

from __future__ import annotations

import copy

import pandas as pd
import streamlit as st

from decision_engine.config import SCENARIOS, SUPPLY_SHORTAGE_EFFECTS
from decision_engine.inputs import DecisionInputError

from dashboard.components import charts
from dashboard.components.theme import badge
from dashboard.components.widgets import chart, page_header, require_analysis, safety_notice, source_caption
from dashboard.services.analysis_service import rerun_decision_engine
from dashboard.services.report_service import explanation_for, ranked_frame, target_by_id
from dashboard.state import get_bundle, review_store, set_bundle

TIERS = ["PRIORITY", "PROMISING", "LOW_PRIORITY", "REVIEW_REQUIRED"]
UNC_CLASSES = ["LOW", "MODERATE", "HIGH", "VERY_HIGH"]


def _scenario_controls(bundle) -> None:
    cfg = bundle.decision_report["configuration"]
    with st.expander(f"Scoring configuration — scenario **{cfg['scenario_name']}**, "
                     f"supply-shortage effect **{cfg['supply_shortage_effect']}**"):
        st.caption(cfg["weights_status"])
        st.dataframe(pd.DataFrame([cfg["criterion_weights"]]), hide_index=True)
        c = st.columns(3)
        scen = c[0].selectbox("Scenario", list(SCENARIOS), index=list(SCENARIOS).index(cfg["scenario_name"])
                              if cfg["scenario_name"] in SCENARIOS else 0, key="de_scen")
        eff = c[1].selectbox("Supply-shortage effect", ["scenario default", *SUPPLY_SHORTAGE_EFFECTS], key="de_eff")
        if c[2].button("Re-score with existing Decision Engine", key="de_rescore"):
            try:
                new = copy.copy(bundle)
                new.decision_report = rerun_decision_engine(bundle, scen, None if eff == "scenario default" else eff)
                new.decision_report_paths = {}
                set_bundle(new)
                st.rerun()
            except (DecisionInputError, ValueError) as exc:
                st.error(f"Re-scoring failed: {exc}")
        st.caption("Re-scoring reuses the loaded Stage 4 result and is not saved to disk.")


def _render_simulated() -> None:
    bundle = get_bundle()
    page_header("Agentic AI", "Exploration Decision Engine",
                "Stage 5 ranked targets with transparent score breakdowns, uncertainty, production risk and sensitivity.")
    if not require_analysis(bundle, need_decision=True):
        return
    source_caption(bundle)
    dr = bundle.decision_report
    _scenario_controls(bundle)
    ranked = ranked_frame(dr)
    ranked["review_status"] = ranked["location_id"].map(review_store().status_for(ranked["location_id"]))

    sm = dr["summary"]
    c = st.columns(4)
    c[0].metric("Targets ranked", f"{len(ranked):,}")
    c[1].metric("PRIORITY / PROMISING", f"{sm['tier_counts'].get('PRIORITY', 0)} / {sm['tier_counts'].get('PROMISING', 0)}")
    c[2].metric("Max strategic priority", f"{sm['strategic_priority']['max']:.1f}",
                help=f"PRIORITY threshold: {dr['configuration']['priority_threshold']}")
    c[3].metric("Max geological prospectivity", f"{sm['geological_prospectivity']['max']:.1f}")

    with st.container(border=True):
        c = st.columns([2, 2, 2, 2])
        zones = c[0].multiselect("Geological zone", sorted(ranked["geological_zone"].unique()), key="de_zone")
        tiers = c[1].multiselect("Priority tier", TIERS, key="de_tier")
        uncs = c[2].multiselect("Uncertainty class", UNC_CLASSES, key="de_unc")
        min_score = c[3].slider("Min strategic score", 0.0, 100.0, 0.0, 1.0, key="de_min")
    f = ranked
    if zones:
        f = f[f["geological_zone"].isin(zones)]
    if tiers:
        f = f[f["final_tier"].isin(tiers)]
    if uncs:
        f = f[f["uncertainty_class"].isin(uncs)]
    f = f[f["strategic_priority_score"] >= min_score]
    st.caption(f"{len(f):,} of {len(ranked):,} targets match the filters.")

    t_rank, t_break, t_detail, t_sens = st.tabs(["Ranked targets", "Score breakdowns", "Target detail & reasons", "Sensitivity"])

    with t_rank:
        cols = ["rank", "location_id", "geological_zone", "exploration_stage", "strategic_priority_score",
                "geological_prospectivity_score", "geological_rank", "final_tier", "resource_category",
                "resource_uncertainty_pct", "uncertainty_class", "risk_level", "supply_gap_kt_yr",
                "review_status", "human_review_required", "drilling_authorised"]
        st.dataframe(
            f[cols], hide_index=True, height=480,
            column_config={
                "strategic_priority_score": st.column_config.ProgressColumn("Strategic priority", min_value=0, max_value=100, format="%.1f"),
                "geological_prospectivity_score": st.column_config.ProgressColumn("Geological prospectivity", min_value=0, max_value=100, format="%.1f"),
                "resource_uncertainty_pct": st.column_config.NumberColumn("Uncertainty %", format="%.1f"),
            },
        )
        chart(charts.scatter(f, "geological_prospectivity_score", "strategic_priority_score", color="final_tier",
                             hover=["geological_zone", "risk_level", "resource_category"],
                             title="Geological prospectivity (geology only) vs strategic priority"), key="de_geo_vs_strat")

    with t_break:
        n = st.slider("Targets to show", 5, max(5, min(40, len(f))), min(15, max(5, len(f))), key="de_break_n") if len(f) > 5 else len(f)
        chart(charts.score_breakdown(f, top_n=n, title="Strategic priority contributions (points)"), key="de_breakdown")
        st.caption("Each bar is the sum of weight × normalised criterion × 100. Production/supply risk is reported "
                   "separately and never enters the geological prospectivity score.")

    with t_detail:
        if f.empty:
            st.info("No targets match the filters.")
        else:
            loc = st.selectbox("Select target", f["location_id"].tolist(),
                               format_func=lambda i: f"#{int(f.loc[f.location_id == i, 'rank'].iloc[0])} · {i}", key="de_loc")
            t = target_by_id(dr, loc)
            card = explanation_for(dr, loc)
            st.markdown(f"{badge(t['final_tier'])}{badge('HUMAN REVIEW REQUIRED', 'warn')}"
                        f"{badge('drilling_authorised: false', 'bad')}", unsafe_allow_html=True)
            a, b = st.columns([3, 2])
            with a:
                chart(charts.criterion_waterfall(t["score_breakdown"], f"{loc} — score build-up"), key="de_waterfall")
            with b:
                st.markdown("**Reasons behind the ranking**")
                st.write(card["explanation"])
            c1, c2, c3 = st.columns(3)
            with c1:
                st.markdown("**Criterion components (0–1)**")
                rows = []
                for crit, d in t["score_breakdown"].items():
                    comps = d.get("components", {})
                    for k, v in comps.items():
                        if isinstance(v, (int, float)) or v is None:
                            rows.append({"criterion": crit, "component": k, "value": v,
                                         "sub-weight": d.get("effective_subweights", {}).get(k)})
                st.dataframe(pd.DataFrame(rows), hide_index=True)
            with c2:
                st.markdown("**Production risk (separate)**")
                st.json({k: v for k, v in t["production_risk"].items() if k != "agent_weights"}, expanded=True)
            with c3:
                st.markdown("**Evidence used**")
                st.json(t["evidence"], expanded=True)
            unc = next((u for u in dr["resource_uncertainty"]["locations"] if u["location_id"] == loc), None)
            if unc:
                st.markdown(f"**Resource uncertainty:** {unc['uncertainty_class']} ({unc['resource_uncertainty_pct']}%) — "
                            f"contained Mn {unc['contained_mn_Mt_range']['low']:.3f} / {unc['contained_mn_Mt_range']['base']:.3f} / "
                            f"{unc['contained_mn_Mt_range']['high']:.3f} Mt (low / base / high)")
            if t["gating_reasons"]:
                st.warning("Gating: " + " ".join(t["gating_reasons"]))

    with t_sens:
        sw = dr["sensitivity_analysis"]["weights"]
        c = st.columns(3)
        c[0].markdown(f"**Robustness**<br>{badge(sw['robustness'], 'ok' if sw['robustness'] == 'HIGH' else 'warn')}",
                      unsafe_allow_html=True)
        c[1].metric("Min Spearman ρ", sw["min_spearman"])
        c[2].metric("Min top-10 overlap", f"{sw['min_top10_overlap']}/10")
        chart(charts.sensitivity_chart(sw["runs"], f"Each criterion weight ±{int(sw['perturbation'] * 100)}%"), key="de_sens")
        st.caption(sw["note"])
        alt = dr["sensitivity_analysis"]["supply_shortage_interpretation"]
        st.markdown(f"**Supply-shortage interpretation** (baseline: `{alt['baseline_effect']}`)")
        st.dataframe(pd.DataFrame(alt["alternatives"]).T)
        cmp = dr.get("stage4_comparison", {})
        if cmp.get("available"):
            st.markdown(f"**Versus Stage 4 Exploration Decision Agent:** Spearman {cmp['spearman_rank_correlation']}, "
                        f"top-10 overlap {cmp['top10_overlap']}/10")
            for d in cmp["differences_explained"]:
                st.write(f"- {d}")
    safety_notice()


def render() -> None:
    """Mode tabs: the original simulated view (unchanged) first, then the REAL Bharveli view."""
    from dashboard.views.real_pages import real_decision_section
    t_sim, t_real = st.tabs(["SIMULATED portfolio (Stage 5)", "REAL Bharveli targets"])
    with t_sim:
        _render_simulated()
    with t_real:
        real_decision_section()
