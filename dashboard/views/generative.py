"""3. Generative AI (Stage 2) — status only; pending verification."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.widgets import badges, page_header
from dashboard.services.generative_status import (
    load_quality_report, load_synthetic_preview, run_generator, stage2_status,
)


def render() -> None:
    s = stage2_status()
    verified = s["is_complete"]
    page_header("Data", "Generative AI — Synthetic Data (Stage 2)",
                "SDV GaussianCopula synthetic tabular data generation trained on the simulated seed dataset.",
                badges=[(s["status"], None), ("SYNTHETIC FROM SIMULATED SEED", "info")] if verified
                else [(s["status"], None), ("NOT VERIFIED", "bad")])

    if verified:
        st.success(f"**Stage 2 output verified against the simulated seed** (strategy `{s['strategy']}`): "
                   f"all {len(s['checks'])} acceptance criteria are met by the saved dataset.")
        st.info(s["scope"])
    else:
        st.warning(
            "**Stage 2 output is not verified.** Nothing on this page should be read as a completed "
            "Stage 2 result until every acceptance criterion is met."
        )
    for r in s["reasons"]:
        st.write(f"- {r}")

    if s["checks"]:
        st.subheader("Acceptance criteria (from the saved quality report)")
        st.dataframe(pd.DataFrame([{**c, "value": str(c["value"]), "result": "PASS" if c["passed"] else "FAIL"}
                                   for c in s["checks"]]).drop(columns=["passed"]), hide_index=True)

    c = st.columns(3)
    with c[0]:
        st.markdown("**Dependencies**")
        badges([(f"sdv: {'installed' if s['dependencies']['sdv'] else 'missing'}", "ok" if s['dependencies']['sdv'] else "bad"),
                (f"ctgan: {'installed' if s['dependencies']['ctgan'] else 'missing'}", "ok" if s['dependencies']['ctgan'] else "bad")])
    with c[1]:
        st.markdown("**Expected outputs**")
        st.dataframe(pd.DataFrame([{"output": k, "present": v} for k, v in s["outputs"].items()]),
                     hide_index=True)
    with c[2]:
        st.markdown("**Connection point**")
        st.code(s["entrypoint"], language="text")
        st.caption("The dashboard calls this existing function directly once SDV is available — "
                   "no dashboard rebuild is required.")

    st.subheader("Implementation")
    for m in s["modules"]:
        with st.expander(f"{m['file']}  ·  {len(m['functions'])} functions  ·  {m.get('lines', 0)} lines",
                         expanded=False):
            if not m["exists"]:
                st.error("File not found.")
                continue
            st.caption(m["docstring"])
            st.dataframe(pd.DataFrame(m["functions"]), hide_index=True)

    st.subheader("Run synthetic generation")
    if not s["can_generate"]:
        st.info("Generation is disabled here because SDV is not installed in this environment. Synthetic "
                "data is generated in the separate Stage 2 environment (mn-stage2) with "
                "`python generative_ai/data_generator.py` (default strategy: zone_hierarchical).")
    n = st.number_input("Records", 50, 5000, 500, step=50, disabled=not s["can_generate"])
    if st.button("Generate synthetic dataset", disabled=not s["can_generate"], icon=":material/auto_awesome:"):
        with st.spinner("Running existing Stage 2 generator…"):
            try:
                run_generator(int(n))
                st.success("Generator finished. Outputs still require Stage 2 verification.")
            except Exception as exc:
                st.error(f"Generation failed: {exc}")

    preview = load_synthetic_preview()
    if preview is not None:
        st.subheader("Synthetic data preview" + ("" if verified else " (unverified)"))
        st.dataframe(preview, hide_index=True)
    q = load_quality_report()
    if q:
        with st.expander("Stage 2 quality report" + ("" if verified else " (unverified)")):
            st.json(q, expanded=False)
    if s["plots"]:
        st.caption(f"Stage 2 plots present: {', '.join(s['plots'])}")
