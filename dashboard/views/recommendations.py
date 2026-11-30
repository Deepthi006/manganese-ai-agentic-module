"""9. Recommendations and Reports."""

from __future__ import annotations

import pathlib

import pandas as pd
import streamlit as st

from dashboard.components.theme import badge
from dashboard.components.widgets import page_header, require_analysis, safety_notice, source_caption
from dashboard.services.analysis_service import list_decision_reports, list_stage4_reports
from dashboard.services.data_service import processed_dataset, to_csv_bytes
from dashboard.services.report_service import (
    json_bytes, missing_evidence_frame, ranked_targets_csv, step_outputs, summary_markdown, warnings_list,
)
from dashboard.state import get_bundle, review_store


def _render_simulated() -> None:
    bundle = get_bundle()
    page_header("Outputs", "Recommendations & Reports",
                "Evidence-based recommendations from the Stage 5 Decision Engine, warnings, review status and downloads.")
    if not require_analysis(bundle, need_decision=True):
        return
    source_caption(bundle)
    dr = bundle.decision_report
    recs = dr["recommendations"]
    store = review_store()
    status = store.status_for([t["location_id"] for t in dr["ranked_targets"]])

    t_targets, t_port, t_warn, t_review, t_dl = st.tabs(
        ["Target recommendations", "Portfolio recommendations", "Missing evidence & warnings", "Review status", "Downloads"])

    with t_targets:
        st.caption(f"Recommendation cards for the top {len(recs['target_recommendations'])} targets. "
                   "Suggested activities are investigations for a geologist to consider — never instructions to drill.")
        for card in recs["target_recommendations"]:
            with st.container(border=True):
                st.markdown(
                    f"#### #{card['rank']} · {card['location_id']}  "
                    f"{badge(card['final_tier'])}{badge(status.get(card['location_id']))}"
                    f"{badge('drilling_authorised: false', 'bad')}", unsafe_allow_html=True)
                c = st.columns(3)
                c[0].metric("Strategic priority", f"{card['strategic_priority_score']:.1f}")
                c[1].metric("Geological prospectivity", f"{card['geological_prospectivity_score']:.1f}")
                c[2].metric("Strongest driver", card["strongest_driver"].replace("_", " "))
                st.markdown(f"**Recommended activity (subject to human review):** {card['suggested_next_investigation']}")
                with st.expander("Evidence and explanation"):
                    st.write(card["explanation"])
                    st.json(card["evidence"], expanded=False)

    with t_port:
        for r in recs["portfolio_recommendations"]:
            with st.container(border=True):
                st.markdown(f"**{r['id']} · {r['type'].replace('_', ' ').title()}**  {badge('HUMAN REVIEW REQUIRED', 'warn')}",
                            unsafe_allow_html=True)
                st.write(r["text"])
                with st.expander("Supporting evidence"):
                    st.json(r["evidence"], expanded=False)
        lim = step_outputs(bundle.pipeline_result, "step4_recommendation").get("limitations_and_caveats", [])
        if lim:
            with st.expander("Limitations and caveats (Recommendation Agent, Stage 4)"):
                for item in lim:
                    st.write(f"- {item}")

    with t_warn:
        me = missing_evidence_frame(dr)
        st.markdown("**Missing evidence / gating flags (Stage 5)**")
        if me.empty:
            st.success("No target has missing evidence or gating flags in this run.")
        else:
            st.dataframe(me, hide_index=True)
        st.markdown("**Critic warnings**")
        st.caption("The project has no dedicated critic agent. Warnings below are collected from the Data "
                   "Validation Agent, the Stage 4 Recommendation Agent's risk alerts, Stage 5 gating and run errors.")
        w = warnings_list(bundle)
        if w:
            st.dataframe(pd.DataFrame(w), hide_index=True, height=360)
        else:
            st.success("No warnings were raised.")

    with t_review:
        counts = store.summary(status.keys())
        c = st.columns(4)
        for col, (k, v) in zip(c, counts.items()):
            col.metric(k.replace("_", " ").title(), v)
        st.caption("Every target requires human geological review. Decisions are recorded on the Human Review page.")
        if recs["review_required_items"]:
            st.warning(f"{len(recs['review_required_items'])} target(s) flagged REVIEW_REQUIRED by the engine.")

    with t_dl:
        pr = bundle.pipeline_result
        run_id = pr.get("run_id")
        scen = dr["configuration"]["scenario_name"]
        c = st.columns(2)
        with c[0]:
            st.download_button("Ranked targets (CSV)", ranked_targets_csv(dr), f"ranked_targets_{run_id}_{scen}.csv",
                               "text/csv", icon=":material/table_view:", key="dl_ranked")
            st.download_button("Decision report (JSON)", json_bytes(dr), f"decision_report_{run_id}_{scen}.json",
                               "application/json", icon=":material/data_object:", key="dl_decision")
            st.download_button("Orchestration report (JSON)", json_bytes(pr), f"orchestration_report_{run_id}.json",
                               "application/json", icon=":material/account_tree:", key="dl_orch")
        with c[1]:
            st.download_button("Executive summary (Markdown)",
                               summary_markdown(bundle, store.summary(status.keys())).encode("utf-8"),
                               f"summary_{run_id}.md", "text/markdown", icon=":material/description:", key="dl_summary")
            st.download_button("Human review decisions (CSV)", to_csv_bytes(store.history()),
                               "human_review_decisions.csv", "text/csv", icon=":material/rate_review:", key="dl_reviews")
            if bundle.dataset is not None:
                st.download_button("Processed dataset with Stage 5 scores (CSV)",
                                   to_csv_bytes(processed_dataset(bundle.dataset, dr)),
                                   f"processed_dataset_{run_id}.csv", "text/csv", icon=":material/download:", key="dl_processed")

        st.markdown("**Saved report files**")
        files = list_stage4_reports(include_tests=True) + list_decision_reports()
        if not files:
            st.info("No saved reports found in outputs/reports or outputs/decision_engine.")
        else:
            names = {f"{p.parent.name}/{p.name}": p for p in files}
            pick = st.selectbox("Saved report", list(names), key="dl_saved_pick")
            path: pathlib.Path = names[pick]
            try:
                data = path.read_bytes()
                st.download_button(f"Download {path.name} ({len(data) / 1024:,.0f} KB)", data, path.name,
                                   "application/json", key="dl_saved")
            except OSError as exc:
                st.error(f"Cannot read {path.name}: {exc}")
    safety_notice()


def render() -> None:
    """Mode tabs: the original simulated view (unchanged) first, then the REAL Bharveli view."""
    from dashboard.views.real_pages import real_reports_section
    t_sim, t_real = st.tabs(["SIMULATED portfolio reports", "REAL Bharveli & synthetic downloads"])
    with t_sim:
        _render_simulated()
    with t_real:
        real_reports_section()
