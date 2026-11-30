"""
dashboard/components/widgets.py
================================
Shared Streamlit building blocks (headers, badges, chart wrapper, guards).
"""

from __future__ import annotations

from typing import Optional

import plotly.graph_objects as go
import streamlit as st

from dashboard.components.theme import badge

SAFETY_TEXT = (
    "<b>Human geological review is mandatory.</b> All outputs are decision support from "
    "<b>SIMULATED</b> data using <b>experimental</b> weights. This system never authorises "
    "drilling or any field activity — <code>drilling_authorised</code> is always <b>false</b>."
)

# Filled by app.py so views can link to other pages (empty in isolated tests).
PAGE_REGISTRY: dict = {}


def page_header(kicker: str, title: str, subtitle: str = "", badges: Optional[list] = None) -> None:
    b = "".join(badge(t, k) for t, k in (badges or []))
    st.markdown(
        f'<div class="mx-header"><div class="mx-kicker">{kicker}</div>'
        f'<div class="mx-title">{title}</div>'
        f'<div class="mx-sub">{subtitle}</div>'
        f'{"<div style=margin-top:8px>" + b + "</div>" if b else ""}</div>',
        unsafe_allow_html=True,
    )


def badges(items: list) -> None:
    st.markdown("".join(badge(t, k) for t, k in items), unsafe_allow_html=True)


def safety_notice() -> None:
    st.markdown(f'<div class="mx-safety">{SAFETY_TEXT}</div>', unsafe_allow_html=True)


def chart(fig: go.Figure, key: Optional[str] = None) -> None:
    st.plotly_chart(fig, theme=None, key=key,
                    config={"displaylogo": False, "responsive": True})


def link_to(page_key: str, label: str) -> None:
    page = PAGE_REGISTRY.get(page_key)
    if page is not None:
        st.page_link(page, label=label, icon=":material/arrow_forward:")


def require_analysis(bundle, need_decision: bool = False) -> bool:
    """Show a helpful message and return False when results are missing."""
    if bundle is None or not bundle.stage4_ok:
        st.info(
            "No successful analysis is available yet. Open the **Agentic AI Control Centre** "
            "and click **Run Analysis** to execute the Stage 4 orchestrator on the active dataset."
        )
        if bundle is not None and bundle.errors:
            with st.expander("Details"):
                for e in bundle.errors:
                    st.write(f"- {e}")
        link_to("control", "Go to Agentic AI Control Centre")
        return False
    if need_decision and not bundle.decision_report:
        st.warning("Stage 4 results are loaded, but no Stage 5 Decision Engine report is available. "
                   "Re-run the analysis from the Control Centre.")
        for e in bundle.errors:
            st.caption(e)
        link_to("control", "Go to Agentic AI Control Centre")
        return False
    return True


def source_caption(bundle) -> None:
    if bundle is None:
        return
    path = bundle.stage4_report_path or "not saved"
    st.caption(f"Results source: **{bundle.source}** · Stage 4 run `{bundle.run_id}` · "
               f"dataset: {bundle.dataset_label} · report: `{path}`")
