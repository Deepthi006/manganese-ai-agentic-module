"""
dashboard/components/theme.py
==============================
Colour palette and CSS for the dark charcoal/navy mining-intelligence theme.
"""

from __future__ import annotations

import html

PALETTE = {
    "bg":       "#0F141C",
    "panel":    "#171E2B",
    "panel_2":  "#1E2736",
    "border":   "#2A3547",
    "text":     "#E6E9EF",
    "muted":    "#8C97A8",
    "orange":   "#F28C28",   # primary accent
    "green":    "#5BAF7A",   # geological green
    "amber":    "#E8C547",
    "red":      "#E5484D",
    "blue":     "#5B8DEF",
    "slate":    "#7A8699",
    "teal":     "#2BB3A3",   # positive indicators / real-data highlight
}

# Categorical sequence for zones / categories (orange & green lead)
SEQUENCE = ["#F28C28", "#5BAF7A", "#5B8DEF", "#E8C547", "#B07CC6", "#4FB6C2", "#D9776B", "#9AA5B8"]

RISK_COLORS = {"CRITICAL": PALETTE["red"], "HIGH": PALETTE["orange"],
               "MEDIUM": PALETTE["amber"], "LOW": PALETTE["green"]}
TIER_COLORS = {"PRIORITY": PALETTE["orange"], "PROMISING": PALETTE["green"],
               "LOW_PRIORITY": PALETTE["slate"], "REVIEW_REQUIRED": PALETTE["red"]}
CATEGORY_COLORS = {"Measured": PALETTE["green"], "Indicated": PALETTE["blue"], "Inferred": PALETTE["amber"]}
REVIEW_COLORS = {"PENDING_HUMAN_REVIEW": PALETTE["amber"], "APPROVE": PALETTE["green"],
                 "NEEDS_MORE_EVIDENCE": PALETTE["blue"], "REJECT": PALETTE["red"]}
STATUS_KIND = {
    "SUCCESS": "ok", "COMPLETE": "ok", "PASSED": "ok", "APPROVE": "ok",
    "PARTIAL": "warn", "PENDING_VERIFICATION": "warn", "OUTPUT_PRESENT_UNVERIFIED": "warn",
    "VERIFIED_AGAINST_SIMULATED_SEED": "ok", "OUTPUT_PRESENT_CRITERIA_NOT_MET": "bad",
    "PENDING_HUMAN_REVIEW": "warn", "NEEDS_MORE_EVIDENCE": "info", "SIMULATED": "info",
    "FAILED": "bad", "ERROR": "bad", "REJECT": "bad", "NOT_RUN": "muted", "UNKNOWN": "muted",
}

CSS = f"""
<style>
:root {{
  --mx-orange: {PALETTE['orange']}; --mx-green: {PALETTE['green']};
  --mx-panel: {PALETTE['panel']}; --mx-border: {PALETTE['border']}; --mx-muted: {PALETTE['muted']};
}}
.block-container {{ padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1400px; }}
h1, h2, h3 {{ letter-spacing: .2px; }}
[data-testid="stSidebar"] {{ border-right: 1px solid var(--mx-border); }}
[data-testid="stMetric"] {{
  background: var(--mx-panel); border: 1px solid var(--mx-border);
  border-left: 3px solid var(--mx-orange); border-radius: 10px; padding: 14px 16px;
}}
[data-testid="stMetricLabel"] p {{ color: var(--mx-muted); font-size: .82rem; text-transform: uppercase; letter-spacing: .6px; }}
[data-testid="stMetricValue"] {{ font-size: 1.65rem; }}
.mx-header {{ border-bottom: 1px solid var(--mx-border); padding-bottom: .6rem; margin-bottom: 1.2rem; }}
.mx-kicker {{ color: var(--mx-orange); font-size: .78rem; font-weight: 700; letter-spacing: 1.6px; text-transform: uppercase; }}
.mx-title {{ font-size: 1.75rem; font-weight: 700; margin: .1rem 0 .2rem 0; }}
.mx-sub {{ color: var(--mx-muted); font-size: .95rem; }}
.mx-badge {{ display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .74rem;
  font-weight: 700; letter-spacing: .5px; border: 1px solid; margin-right: 6px; white-space: nowrap; }}
.mx-ok    {{ color: {PALETTE['green']};  border-color: {PALETTE['green']};  background: rgba(91,175,122,.12); }}
.mx-warn  {{ color: {PALETTE['amber']};  border-color: {PALETTE['amber']};  background: rgba(232,197,71,.12); }}
.mx-bad   {{ color: {PALETTE['red']};    border-color: {PALETTE['red']};    background: rgba(229,72,77,.12); }}
.mx-info  {{ color: {PALETTE['blue']};   border-color: {PALETTE['blue']};   background: rgba(91,141,239,.12); }}
.mx-muted {{ color: {PALETTE['muted']};  border-color: {PALETTE['border']}; background: transparent; }}
.mx-real  {{ color: {PALETTE['teal']};   border-color: {PALETTE['teal']};   background: rgba(43,179,163,.14); }}
.mx-sim   {{ color: {PALETTE['amber']};  border-color: {PALETTE['amber']};  background: rgba(232,197,71,.10); }}
.mx-flow {{ display: flex; flex-wrap: wrap; align-items: stretch; gap: 8px; margin: 6px 0 14px 0; }}
.mx-node {{ background: var(--mx-panel); border: 1px solid var(--mx-border); border-top: 3px solid var(--mx-node, {PALETTE['slate']});
  border-radius: 10px; padding: 10px 12px; min-width: 150px; flex: 1 1 150px; }}
.mx-node .t {{ font-weight: 700; font-size: .86rem; }}
.mx-node .s {{ color: var(--mx-muted); font-size: .76rem; margin-top: 4px; }}
.mx-arrow {{ align-self: center; color: var(--mx-orange); font-weight: 800; font-size: 1.2rem; }}
.mx-card {{ background: var(--mx-panel); border: 1px solid var(--mx-border); border-radius: 10px;
  padding: 14px 18px; margin-bottom: 12px; }}
.mx-card h4 {{ margin: 0 0 6px 0; font-size: 1rem; }}
.mx-safety {{ border: 1px solid {PALETTE['red']}; border-left: 4px solid {PALETTE['red']};
  background: rgba(229,72,77,.08); border-radius: 8px; padding: 10px 14px; font-size: .88rem; }}
.mx-sidebar-brand {{ font-weight: 800; letter-spacing: 1.2px; font-size: .95rem; color: {PALETTE['orange']}; }}
.mx-sidebar-sub {{ color: var(--mx-muted); font-size: .75rem; letter-spacing: .4px; }}
</style>
"""


def badge(text: str, kind: str | None = None) -> str:
    kind = kind or STATUS_KIND.get(str(text).upper(), "muted")
    return f'<span class="mx-badge mx-{kind}">{html.escape(str(text))}</span>'
