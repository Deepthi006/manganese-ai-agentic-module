"""
app.py — MANGANESE EXPLORATION INTELLIGENCE SYSTEM (Stage 6 Streamlit dashboard)

Launch from the project root:
    streamlit run app.py

Integrates the existing Stage 1 dataset, Stage 3 agents, Stage 4 orchestrator
and Stage 5 Decision Engine. UI code lives in dashboard/; business logic stays
in the existing modules and dashboard/services/.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from dashboard import APP_TITLE

st.set_page_config(page_title="Manganese Exploration Intelligence", page_icon=":material/landscape:",
                   layout="wide", initial_sidebar_state="expanded")

from dashboard.components.theme import CSS, badge  # noqa: E402
from dashboard.components.widgets import PAGE_REGISTRY  # noqa: E402
from dashboard.services.analysis_service import is_running  # noqa: E402
from dashboard.services.generative_status import stage2_status  # noqa: E402
from dashboard.state import get_bundle  # noqa: E402
from dashboard.views import (  # noqa: E402
    bharveli, control_centre, dataset, decision, generative, geological, human_review,
    overview, real_pages, recommendations, resource, risk,
)

st.markdown(CSS, unsafe_allow_html=True)

PAGES = {
    # 1
    "overview":   st.Page(overview.render, title="Project Overview", icon=":material/dashboard:", url_path="overview", default=True),
    # 2-4  REAL BHARVELI DATA
    "bharveli":   st.Page(bharveli.render, title="Bharveli Exploration Map", icon=":material/satellite_alt:", url_path="bharveli"),
    "ranking":    st.Page(real_pages.render_ranking, title="Target Ranking", icon=":material/format_list_numbered:", url_path="target-ranking"),
    "target":     st.Page(real_pages.render_target, title="Target Analysis", icon=":material/my_location:", url_path="target-analysis"),
    # 5, 6, 11  Agentic AI
    "control":    st.Page(control_centre.render, title="Six-Agent Control Centre", icon=":material/smart_toy:", url_path="control-centre"),
    "trace":      st.Page(real_pages.render_trace, title="Agent Execution Trace", icon=":material/timeline:", url_path="execution-trace"),
    "decision":   st.Page(decision.render, title="Decision Engine", icon=":material/leaderboard:", url_path="decision-engine"),
    # 7, 8  Generative AI
    "generative": st.Page(generative.render, title="Generative AI", icon=":material/auto_awesome:", url_path="generative-ai"),
    "synquality": st.Page(real_pages.render_synthetic_quality, title="Synthetic Data Quality", icon=":material/query_stats:", url_path="synthetic-quality"),
    # 9, 10 + existing analysis pages
    "resource":   st.Page(resource.render, title="Resource Assessment", icon=":material/diamond:", url_path="resource"),
    "risk":       st.Page(risk.render, title="Production Risk", icon=":material/warning:", url_path="production-risk"),
    "geological": st.Page(geological.render, title="Geological Analysis (simulated)", icon=":material/terrain:", url_path="geological"),
    "dataset":    st.Page(dataset.render, title="Dataset Management", icon=":material/table_chart:", url_path="dataset"),
    # 12-14  Governance & outputs
    "review":     st.Page(human_review.render, title="Human Review", icon=":material/rate_review:", url_path="human-review"),
    "provenance": st.Page(real_pages.render_provenance, title="Data Quality & Provenance", icon=":material/verified:", url_path="provenance"),
    "recs":       st.Page(recommendations.render, title="Reports & Downloads", icon=":material/description:", url_path="reports"),
}
PAGE_REGISTRY.update(PAGES)

nav = st.navigation({
    "Portfolio":            [PAGES["overview"]],
    "Bharveli Exploration": [PAGES["bharveli"], PAGES["ranking"], PAGES["target"]],
    "Agentic AI":           [PAGES["control"], PAGES["trace"], PAGES["decision"]],
    "Generative AI":        [PAGES["generative"], PAGES["synquality"]],
    "Analysis":             [PAGES["resource"], PAGES["risk"], PAGES["geological"], PAGES["dataset"]],
    "Governance & Outputs": [PAGES["review"], PAGES["provenance"], PAGES["recs"]],
}, position="sidebar")

with st.sidebar:
    st.markdown(f'<div class="mx-sidebar-brand">{APP_TITLE}</div>'
                '<div class="mx-sidebar-sub">Agentic AI · Decision Support · Simulated data</div>',
                unsafe_allow_html=True)
    st.divider()
    bundle = get_bundle()
    st.markdown("**System status**")
    if bundle and bundle.pipeline_result:
        pr = bundle.pipeline_result
        st.markdown(f"Stage 4 {badge(pr.get('status', 'UNKNOWN'))}<br>"
                    f"Stage 5 {badge('SUCCESS' if bundle.decision_report else 'NOT_RUN')}",
                    unsafe_allow_html=True)
        st.caption(f"Run `{bundle.run_id}` · {bundle.source}")
    else:
        st.markdown(f"Analysis {badge('NOT_RUN')}", unsafe_allow_html=True)
    st.markdown(f"Stage 2 {badge(stage2_status()['status'])}", unsafe_allow_html=True)
    if is_running():
        st.markdown(badge("ANALYSIS RUNNING", "warn"), unsafe_allow_html=True)
    st.divider()
    st.markdown("**Data sources**")
    st.markdown(f"{badge('REAL BHARVELI DATA', 'real')}<br><span class='mx-sidebar-sub'>Bharveli pages and the "
                f"REAL tabs (team satellite model, six agents in real mode)</span><br>{badge('SIMULATED DATA', 'sim')}<br>"
                f"<span class='mx-sidebar-sub'>portfolio pages and SIMULATED tabs (academic demonstration)</span><br>"
                f"{badge('SYNTHETIC (GENERATED) DATA', 'info')}<br><span class='mx-sidebar-sub'>Generative AI pages "
                f"(Stage 2 output)</span>", unsafe_allow_html=True)
    st.divider()
    st.caption("Human geological review is mandatory. Drilling is never authorised by this system.")

nav.run()
