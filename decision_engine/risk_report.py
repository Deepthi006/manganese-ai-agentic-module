"""
decision_engine/risk_report.py
===============================
Stage 5 — Independent production risk report.

Production risk is reported SEPARATELY from geological prospectivity.
The Production Risk Agent's blended risk_score is shown both as-is and
decomposed into:
  - supply shortage severity   (demand > predicted production)
  - operational / data risk    (resource uncertainty + exploration stage)
See scoring.decompose_risk for the exact formula.

All production and demand figures are SIMULATED.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from decision_engine.scoring import supply_effect_explanation

RISK_LEVEL_ORDER = ("CRITICAL", "HIGH", "MEDIUM", "LOW")


def _group(targets: list[dict], key: str) -> dict:
    groups = defaultdict(list)
    for t in targets:
        groups[t[key]].append(t)
    out = {}
    for name, items in sorted(groups.items()):
        prod = sum(float(t["evidence"]["predicted_production_kt_yr"]) for t in items)
        dem = sum(float(t["evidence"]["expected_demand_kt_yr"]) for t in items)
        levels = {lv: 0 for lv in RISK_LEVEL_ORDER}
        for t in items:
            lv = t["production_risk"].get("risk_level")
            levels[lv] = levels.get(lv, 0) + 1
        out[name] = {
            "locations":                 len(items),
            "total_production_kt_yr":    round(prod, 3),
            "total_demand_kt_yr":        round(dem, 3),
            "total_supply_gap_kt_yr":    round(sum(float(t["production_risk"]["supply_gap_kt_yr"]) for t in items), 3),
            "coverage_pct":              round(prod / dem * 100, 2) if dem else None,
            "mean_agent_risk_score":     round(float(np.mean([t["production_risk"]["agent_risk_score"] for t in items])), 3),
            "mean_supply_shortage_points": round(float(np.mean([t["production_risk"]["supply_shortage_points"] for t in items])), 3),
            "mean_operational_data_risk_points": round(float(np.mean([t["production_risk"]["operational_data_risk_points"] for t in items])), 3),
            "risk_level_counts":         levels,
        }
    return out


def build_risk_report(targets: list[dict], risk_outputs: dict, supply_effect: str,
                      high_score_threshold: float) -> dict:
    """Assemble the production risk report from scored targets + agent outputs."""
    level_counts = {lv: 0 for lv in RISK_LEVEL_ORDER}
    for t in targets:
        lv = t["production_risk"].get("risk_level")
        level_counts[lv] = level_counts.get(lv, 0) + 1

    hotspots = [
        {
            "rank": t["rank"],
            "location_id": t["location_id"],
            "geological_zone": t["geological_zone"],
            "strategic_priority_score": t["strategic_priority_score"],
            "geological_prospectivity_score": t["geological_prospectivity_score"],
            "risk_level": t["production_risk"]["risk_level"],
            "supply_gap_kt_yr": t["production_risk"]["supply_gap_kt_yr"],
            "supply_shortage_points": t["production_risk"]["supply_shortage_points"],
            "operational_data_risk_points": t["production_risk"]["operational_data_risk_points"],
        }
        for t in targets
        if t["strategic_priority_score"] >= high_score_threshold
        and t["production_risk"].get("risk_level") in ("CRITICAL", "HIGH")
    ]

    shortage = [t["production_risk"]["supply_shortage_points"] for t in targets]
    op = [t["production_risk"]["operational_data_risk_points"] for t in targets]

    return {
        "interpretation": {
            "agent_risk_score_formula": (
                "risk_score = 100 × (0.40·gap_score + 0.30·uncertainty/100 + 0.30·stage_risk) "
                "— Production Risk Agent (Stage 3)."
            ),
            "supply_shortage_component": "0.40·gap_score part — severity of demand exceeding predicted production.",
            "operational_data_component": "0.30·uncertainty + 0.30·stage_risk part — resource/data and project-maturity risk.",
            "effect_on_strategic_priority": supply_effect_explanation(supply_effect),
            "effect_on_geological_prospectivity": "None — production risk never enters the geological prospectivity score.",
            "supply_shortage_effect": supply_effect,
        },
        "agent_summary": risk_outputs.get("risk_summary", {}),
        "agent_risk_level_counts": risk_outputs.get("risk_level_counts", {}),
        "risk_level_counts": level_counts,
        "decomposition_summary": {
            "mean_supply_shortage_points":       round(float(np.mean(shortage)), 3),
            "mean_operational_data_risk_points": round(float(np.mean(op)), 3),
            "locations_with_supply_shortage":    int(sum(1 for s in shortage if s > 0.01)),
        },
        "by_zone": _group(targets, "geological_zone"),
        "by_exploration_stage": _group(targets, "exploration_stage"),
        "high_priority_high_risk_targets": hotspots,
        "supply_risk_flag_analysis": risk_outputs.get("supply_risk_flag_analysis", {}),
        "disclaimer": "All production and demand figures are SIMULATED — not real market data.",
    }
