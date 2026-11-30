"""10. Human Review — explicit, persisted reviewer decisions (never drilling authorisation)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components import charts
from dashboard.components.theme import REVIEW_COLORS, badge
from dashboard.components.widgets import chart, page_header, require_analysis, source_caption
from dashboard.services.report_service import explanation_for, ranked_frame, target_by_id
from dashboard.services.review_service import (
    COMMENT_REQUIRED, DECISION_MEANING, PENDING, REVIEW_OPTIONS, ReviewError,
)
from dashboard.state import get_bundle, review_store


def _render_simulated() -> None:
    bundle = get_bundle()
    page_header("Outputs", "Human Geological Review",
                "Record explicit reviewer decisions for each exploration target. Decisions persist in a local "
                "SQLite database.", badges=[("drilling_authorised: ALWAYS FALSE", "bad")])
    if not require_analysis(bundle, need_decision=True):
        return
    source_caption(bundle)
    store = review_store()
    dr = bundle.decision_report
    ranked = ranked_frame(dr)
    ranked["review_status"] = ranked["location_id"].map(store.status_for(ranked["location_id"]))

    st.markdown(
        '<div class="mx-safety"><b>APPROVE</b> means approved for further investigation <i>planning</i> only. '
        "No separate authorised geological approval workflow exists in this system, so no selection here can "
        "authorise drilling. The database rejects any record with drilling_authorised ≠ false.</div>",
        unsafe_allow_html=True)
    st.write("")

    counts = ranked["review_status"].value_counts().reindex(REVIEW_OPTIONS, fill_value=0).to_dict()
    a, b = st.columns([1, 2])
    with a:
        chart(charts.donut(counts, "Review status", REVIEW_COLORS), key="hr_donut")
    with b:
        c = st.columns(2)
        for i, (k, v) in enumerate(counts.items()):
            c[i % 2].metric(k.replace("_", " ").title(), v)
        st.caption(f"Database: `{store.path}`")

    with st.container(border=True):
        c = st.columns(3)
        sfilter = c[0].multiselect("Review status", list(REVIEW_OPTIONS), key="hr_status")
        tfilter = c[1].multiselect("Tier", sorted(ranked["final_tier"].unique()), key="hr_tier")
        top_only = c[2].number_input("Show top N ranked", 1, len(ranked), min(50, len(ranked)), key="hr_topn")
    f = ranked.head(int(top_only))
    if sfilter:
        f = f[f["review_status"].isin(sfilter)]
    if tfilter:
        f = f[f["final_tier"].isin(tfilter)]
    if f.empty:
        st.info("No targets match the filters.")
        return

    left, right = st.columns([2, 3])
    with left:
        st.dataframe(f[["rank", "location_id", "geological_zone", "strategic_priority_score", "final_tier",
                        "risk_level", "review_status"]], hide_index=True, height=520)
    with right:
        loc = st.selectbox("Target to review", f["location_id"].tolist(),
                           format_func=lambda i: f"#{int(ranked.loc[ranked.location_id == i, 'rank'].iloc[0])} · {i}",
                           key="hr_loc")
        if st.session_state.get("hr_flash"):
            st.success(st.session_state.pop("hr_flash"))
        t = target_by_id(dr, loc)
        current = store.status_for([loc])[loc]
        st.markdown(f"Current status: {badge(current)} {badge(t['final_tier'])} "
                    f"{badge('drilling_authorised: false', 'bad')}", unsafe_allow_html=True)
        with st.expander("Evidence and ranking explanation", expanded=False):
            st.write(explanation_for(dr, loc)["explanation"])

        with st.form(key="hr_form", clear_on_submit=True):
            reviewer = st.text_input("Reviewer name *")
            decision = st.radio("Decision *", list(REVIEW_OPTIONS), index=None, horizontal=False,
                                format_func=lambda d: f"{d} — {DECISION_MEANING[d]}")
            comment = st.text_area("Comment / evidence notes",
                                   help=f"Required for {', '.join(COMMENT_REQUIRED)}.")
            submitted = st.form_submit_button("Record decision", type="primary")
        if submitted:
            if decision is None:
                st.error("Select a decision — nothing is recorded without an explicit choice.")
            else:
                try:
                    row = store.record(loc, decision, reviewer, comment, stage4_run_id=bundle.run_id,
                                       strategic_priority_score=t["strategic_priority_score"], final_tier=t["final_tier"])
                    st.session_state["hr_flash"] = (
                        f"Recorded {row['decision']} for {loc} by {row['reviewer']} "
                        f"(drilling_authorised = {row['drilling_authorised']}).")
                    st.rerun()
                except ReviewError as exc:
                    st.error(str(exc))

        hist = store.history(loc)
        st.markdown("**Decision history**")
        if hist.empty:
            st.caption(f"No decisions recorded — status is {PENDING}.")
        else:
            st.dataframe(hist[["recorded_at", "decision", "reviewer", "comment", "stage4_run_id", "drilling_authorised"]],
                         hide_index=True)

    with st.expander("All recorded decisions"):
        allh = store.history()
        if allh.empty:
            st.caption("None yet.")
        else:
            st.dataframe(allh, hide_index=True)


def render() -> None:
    """Mode tabs: the original simulated view (unchanged) first, then the REAL Bharveli view."""
    from dashboard.views.real_pages import real_review_section
    t_sim, t_real = st.tabs(["SIMULATED portfolio targets", "REAL Bharveli targets"])
    with t_sim:
        _render_simulated()
    with t_real:
        real_review_section()
