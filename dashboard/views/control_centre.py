"""7. Agentic AI Control Centre — runs the existing Stage 4 orchestrator (+ Stage 5)."""

from __future__ import annotations

import html
import json

import pandas as pd
import streamlit as st

from decision_engine.config import SCENARIOS, SUPPLY_SHORTAGE_EFFECTS

from dashboard.components.theme import PALETTE, badge
from dashboard.components.widgets import page_header, source_caption
from dashboard.services.analysis_service import AnalysisBusyError, is_running, run_full_analysis
from dashboard.services.report_service import agent_status_table, audit_log_frame, step_outputs
from dashboard.state import RUNNING, get_bundle, get_dataset, get_validation, review_store, set_bundle


def _trim(obj, max_items: int = 15):
    """Shorten long lists inside agent outputs for display."""
    if isinstance(obj, list):
        out = [_trim(x, max_items) for x in obj[:max_items]]
        if len(obj) > max_items:
            out.append(f"… {len(obj) - max_items} more items (full data in the downloadable JSON report)")
        return out
    if isinstance(obj, dict):
        return {k: _trim(v, max_items) for k, v in obj.items()}
    return obj


_STATUS_COLOR = {"SUCCESS": PALETTE["teal"], "PARTIAL": PALETTE["amber"], "FAILED": PALETTE["red"],
                 "NOT_RUN": PALETTE["slate"], "UNKNOWN": PALETTE["slate"]}


def _node(title: str, status: str, summary: str) -> str:
    color = _STATUS_COLOR.get(status, PALETTE["slate"])
    return (f'<div class="mx-node" style="--mx-node:{color}"><div class="t">{html.escape(title)}</div>'
            f'{badge(status)}<div class="s">{html.escape(summary)}</div></div>')


def _workflow(bundle) -> None:
    """Six agents -> Decision Engine -> Human Review, with actual status and key outputs of this run."""
    pr = bundle.pipeline_result or {}
    steps = pr.get("pipeline_steps", {})
    st_of = lambda k: (steps.get(k) or {}).get("status", "NOT_RUN")
    out = lambda k: step_outputs(pr, k)
    val, geo, res, risk = out("step1_validation"), out("step2_geological"), out("step2_resource"), out("step2_risk")
    dec, rec = out("step3_decision"), out("step4_recommendation")
    dr = bundle.decision_report or {}
    zr = geo.get("zone_ranking") or [{}]
    ds = dec.get("decision_summary") or {}
    tiers = (dr.get("summary") or {}).get("tier_counts", {})
    ids = [t["location_id"] for t in dr.get("ranked_targets", [])]
    pending = review_store().summary(ids).get("PENDING_HUMAN_REVIEW", 0) if ids else 0
    arrow = '<div class="mx-arrow">&#10140;</div>'
    parallel = "".join(_node(*n) for n in [
        ("2 · Geological Analysis", st_of("step2_geological"), f"top zone: {zr[0].get('zone', '—')}"),
        ("3 · Resource Assessment", st_of("step2_resource"),
         f"contained Mn {res.get('total_contained_mn_Mt', 0):,.1f} Mt (simulated)"),
        ("4 · Production Risk", st_of("step2_risk"),
         f"CRITICAL {(risk.get('risk_level_counts') or {}).get('CRITICAL', 0)} · HIGH {(risk.get('risk_level_counts') or {}).get('HIGH', 0)}"),
    ])
    flow = "".join([
        _node("Dataset", "SUCCESS" if bundle.dataset is not None else "NOT_RUN",
              f"{len(bundle.dataset) if bundle.dataset is not None else 0} rows · {bundle.dataset_label}"), arrow,
        _node("1 · Data Validation (critical)", st_of("step1_validation"), f"quality {val.get('quality_score', '—')} %"), arrow,
        f'<div style="display:flex;flex-direction:column;gap:6px;flex:1 1 170px">{parallel}</div>', arrow,
        _node("5 · Exploration Decision", st_of("step3_decision"),
              f"PRIORITY {ds.get('priority_count', 0)} · PROMISING {ds.get('promising_count', 0)}"), arrow,
        _node("6 · Recommendation", st_of("step4_recommendation"),
              f"{len(rec.get('top_location_recommendations') or [])} cards · {len(rec.get('risk_alerts') or [])} alerts"), arrow,
        _node("Decision Engine (Stage 5)", "SUCCESS" if dr else "NOT_RUN",
              f"PRIORITY {tiers.get('PRIORITY', 0)} · PROMISING {tiers.get('PROMISING', 0)} · LOW {tiers.get('LOW_PRIORITY', 0)}"), arrow,
        _node("Human Review", "PARTIAL" if pending else ("SUCCESS" if ids else "NOT_RUN"),
              f"{pending} pending · drilling never authorised"),
    ])
    st.markdown(f'<div class="mx-flow">{flow}</div>', unsafe_allow_html=True)
    st.caption("Agents 2–4 run in parallel. Every Decision Engine target requires human geological review; "
               "the system never authorises drilling.")


def _run(df, label, save, scenario, effect) -> None:
    st.session_state[RUNNING] = True
    progress = st.progress(0.0, text="Queued")
    with st.status("Running Stage 4 orchestrator + Stage 5 Decision Engine…", expanded=True) as status:
        def cb(frac: float, msg: str) -> None:
            progress.progress(min(max(frac, 0.0), 1.0), text=msg)
            status.write(msg)
        try:
            bundle = run_full_analysis(df, label, save_reports=save, scenario=scenario,
                                       supply_effect=None if effect == "scenario default" else effect,
                                       progress_cb=cb)
        except AnalysisBusyError as exc:
            status.update(label=str(exc), state="error")
            st.session_state[RUNNING] = False
            return
        finally:
            st.session_state[RUNNING] = False
        ok = bundle.stage4_ok and bundle.decision_report is not None
        status.update(label="Analysis complete" if ok else "Analysis finished with errors",
                      state="complete" if ok else "error", expanded=not ok)
    set_bundle(bundle)
    if ok:
        st.toast("Analysis complete — all pages now show the new results.", icon=":material/check_circle:")


def _render_simulated() -> None:
    page_header("Agentic AI", "Agentic AI Control Centre",
                "Execute the existing Stage 4 orchestrator (six specialist agents) followed by the Stage 5 "
                "Decision Engine. Agents are not re-implemented in the dashboard.",
                badges=[("SIMULATED DATA", "sim"), ("HUMAN REVIEW REQUIRED", "warn")])
    st.caption("The six agents and the Decision Engine run on the active dataset (the SIMULATED dataset by default). "
               "Real Bharveli targets are shown separately on the Bharveli Exploration page and are not mixed in here.")

    df, prov = get_dataset()
    validation = get_validation(df)
    with st.container(border=True):
        st.markdown(f"**Active dataset:** {badge(prov['label'], 'info' if prov.get('is_simulated') else 'warn')} "
                    f"{len(df) if df is not None else 0:,} rows", unsafe_allow_html=True)
        if validation is not None and not validation["is_valid"]:
            st.warning("This dataset failed validation in Dataset Management. The orchestrator will halt at the "
                       "critical Data Validation Agent — you can still run it to see the failure handling.")
        c = st.columns(3)
        scenario = c[0].selectbox("Decision Engine scenario", list(SCENARIOS), key="cc_scenario",
                                  help="All weights are initial experimental weights.")
        effect = c[1].selectbox("Supply-shortage effect", ["scenario default", *SUPPLY_SHORTAGE_EFFECTS], key="cc_effect")
        save = c[2].checkbox("Save reports to outputs/", value=True, key="cc_save",
                             help="Stage 4 → outputs/reports/, Stage 5 → outputs/decision_engine/")
        busy = is_running() or st.session_state.get(RUNNING, False)
        clicked = st.button("Run Analysis", type="primary", icon=":material/play_arrow:",
                            disabled=busy or df is None, key="cc_run")
        if busy:
            st.info("An analysis is currently running — duplicate execution is blocked.")
    if clicked and df is not None:
        _run(df, prov["label"], save, scenario, effect)

    bundle = get_bundle()
    if bundle is None or bundle.pipeline_result is None:
        st.info("No analysis results yet. Click **Run Analysis** to execute the pipeline.")
        if bundle is not None:
            for e in bundle.errors:
                st.error(e)
        return

    st.divider()
    source_caption(bundle)
    pr = bundle.pipeline_result
    c = st.columns(4)
    c[0].markdown(f"**Pipeline status**<br>{badge(pr.get('status', 'UNKNOWN'))}", unsafe_allow_html=True)
    c[1].metric("Duration", f"{pr.get('duration_s') or 0:.2f} s")
    c[2].metric("Agents executed", len(pr.get("pipeline_steps", {})))
    c[3].markdown(f"**Decision Engine**<br>{badge('SUCCESS' if bundle.decision_report else 'NOT_RUN')}",
                  unsafe_allow_html=True)
    if pr.get("error"):
        st.error(f"Pipeline error: {pr['error'].splitlines()[0]}")
    for e in bundle.errors:
        st.error(e)

    st.subheader("Agent workflow")
    _workflow(bundle)

    st.subheader("Agent status")
    table = agent_status_table(pr)
    cols = st.columns(3)
    for i, row in table.iterrows():
        with cols[i % 3].container(border=True):
            st.markdown(f"**{row['agent']}**<br>{badge(row['status'])}"
                        f"<span style='color:#8C97A8;font-size:.82rem'> {row['step']}"
                        f"{f' · {row.duration_s:.3f}s' if pd.notna(row.duration_s) else ''}"
                        f" · errors {row['errors']}</span>", unsafe_allow_html=True)

    st.subheader("Agent outputs")
    for key, step in pr.get("pipeline_steps", {}).items():
        with st.expander(f"{step.get('agent_name', key)} — {step.get('status')}"):
            if step.get("errors"):
                st.error("\n".join(str(e).splitlines()[0] for e in step["errors"]))
            st.json(_trim(step.get("outputs", {})), expanded=False)

    st.subheader("Audit log")
    st.dataframe(audit_log_frame(pr), hide_index=True)
    if bundle.run_log:
        with st.expander(f"Execution log ({len(bundle.run_log)} messages)"):
            st.code("\n".join(bundle.run_log), language="text")
    st.download_button("Download orchestration report (JSON)",
                       json.dumps(pr, indent=2, default=str).encode("utf-8"),
                       f"orchestration_report_{pr.get('run_id')}.json", "application/json",
                       icon=":material/download:", key="cc_dl")


def _real_workflow(rb) -> None:
    """Six agents in REAL_BHARVELI mode -> real Decision Engine -> Human Review (actual outputs)."""
    pr = rb.pipeline_result or {}
    steps = pr.get("pipeline_steps", {})
    st_of = lambda k: (steps.get(k) or {}).get("status", "NOT_RUN")
    o = rb.outputs
    val, geo, res, risk = o("step1_validation"), o("step2_geological"), o("step2_resource"), o("step2_risk")
    dec, rec = o("step3_decision"), o("step4_recommendation")
    de = rb.decision_report or {}
    ids = [t["target_id"] for t in de.get("ranked_targets", [])]
    pending = review_store().summary(ids).get("PENDING_HUMAN_REVIEW", 0) if ids else 0
    arrow = '<div class="mx-arrow">&#10140;</div>'
    share = geo.get("modality_importance_share") or {}
    dom = next(iter(share), "—")
    parallel = "".join(_node(*n) for n in [
        ("2 · Geological Analysis", st_of("step2_geological"),
         f"{len(geo.get('target_analyses', []))} targets explained · dominant SHAP modality: {dom}"),
        ("3 · Resource Assessment", st_of("step2_resource"), "grade/tonnage UNAVAILABLE (no drilling) — not estimated"),
        ("4 · Production Risk", st_of("step2_risk"),
         "target level N/A · official import dependence "
         + (f"{(risk.get('national_supply_context') or {}).get('latest_import_dependence', 0):.0%}"
            if risk.get("national_supply_context") else "n/a")),
    ])
    flow = "".join([
        _node("REAL Bharveli GeoJSON", "SUCCESS" if rb.dataset is not None else "NOT_RUN",
              f"{len(rb.dataset.targets) if rb.dataset else 0} targets · adapter validated"), arrow,
        _node("1 · Data Validation (critical)", st_of("step1_validation"), f"quality {val.get('quality_score', '—')} / 100"), arrow,
        f'<div style="display:flex;flex-direction:column;gap:6px;flex:1 1 170px">{parallel}</div>', arrow,
        _node("5 · Exploration Decision", st_of("step3_decision"),
              f"top {((dec.get('decision_summary') or {}).get('top_target')) or '—'} · "
              f"tier 1: {(dec.get('decision_summary') or {}).get('priority_count', 0)}"), arrow,
        _node("6 · Recommendation", st_of("step4_recommendation"),
              f"{len(rec.get('target_recommendations') or [])} evidence-based cards"), arrow,
        _node("Decision Engine (real mode)", "SUCCESS" if de else "NOT_RUN",
              f"Monte-Carlo rank stability · {len(de.get('sensitivity', []))} sensitivity runs"), arrow,
        _node("Human Review", "PARTIAL" if pending else ("SUCCESS" if ids else "NOT_RUN"),
              f"{pending} pending · drilling never authorised"),
    ])
    st.markdown(f'<div class="mx-flow">{flow}</div>', unsafe_allow_html=True)
    st.caption("PARTIAL means the agent ran correctly but some evidence does not exist in the real data "
               "(it is reported as unavailable instead of being invented).")


def _render_real() -> None:
    from decision_engine.real_mode import SCENARIOS
    from dashboard.services.real_service import run_real_analysis
    from dashboard.state import get_real_bundle, set_real_bundle
    page_header("Agentic AI", "Agentic AI Control Centre — REAL Bharveli mode",
                "The same six agents, switched to REAL_BHARVELI mode by the orchestrator, followed by the "
                "real-mode Decision Engine. No simulated data is used.",
                badges=[("REAL BHARVELI DATA", "real"), ("HUMAN REVIEW REQUIRED", "warn")])
    with st.container(border=True):
        c = st.columns(3)
        scen = c[0].selectbox("Decision Engine scenario", list(SCENARIOS), key="ccr_scenario")
        save = c[1].checkbox("Save reports to outputs/real_bharveli/", value=False, key="ccr_save")
        clicked = c[2].button("Run six agents on real data", type="primary", icon=":material/satellite_alt:",
                              key="ccr_run")
    if clicked:
        with st.status("Running the six agents in REAL_BHARVELI mode…", expanded=False) as status:
            rb = run_real_analysis(scenario=scen, save=save)
            set_real_bundle(rb)
            st.session_state["real_scenario"] = scen
            status.update(label="Real analysis complete" if rb.ok else "Real analysis finished with errors",
                          state="complete" if rb.ok else "error")
    rb = get_real_bundle()
    if rb is None or rb.pipeline_result is None:
        st.error("Real analysis unavailable.")
        return
    pr = rb.pipeline_result
    for e in rb.errors:
        st.error(e)
    c = st.columns(4)
    c[0].markdown(f"**Pipeline status**<br>{badge(pr.get('status', 'UNKNOWN'))}", unsafe_allow_html=True)
    c[1].metric("Duration", f"{pr.get('duration_s') or 0:.3f} s")
    c[2].metric("Agents executed", len(pr.get("pipeline_steps", {})))
    c[3].metric("Run ID", rb.run_id)
    if rb.report_paths:
        st.caption("Saved: " + ", ".join(f"`{p}`" for p in rb.report_paths.values()))
    st.subheader("Agent workflow (real data)")
    _real_workflow(rb)
    st.subheader("Agent outputs (real data)")
    for key, step in pr.get("pipeline_steps", {}).items():
        with st.expander(f"{step.get('agent_name', key)} — {step.get('status')}"):
            for w in step.get("warnings") or []:
                st.warning(w)
            if step.get("errors"):
                st.error("\n".join(str(e).splitlines()[0] for e in step["errors"]))
            st.json(_trim(step.get("outputs", {}), 6), expanded=False)


def render() -> None:
    """Mode tabs: the original simulated Control Centre (unchanged) first, then REAL Bharveli mode."""
    t_sim, t_real = st.tabs(["SIMULATED / SYNTHETIC run", "REAL Bharveli run"])
    with t_sim:
        _render_simulated()
    with t_real:
        _render_real()
