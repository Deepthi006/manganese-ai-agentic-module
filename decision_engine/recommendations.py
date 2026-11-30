"""
decision_engine/recommendations.py
===================================
Stage 5 — Evidence-based recommendations.

Every recommendation:
  - is produced by deterministic templates (no LLM),
  - cites the exact numeric evidence and score contributions behind it,
  - carries requires_human_review=True and drilling_authorised=False.

Nothing here authorises drilling. Suggested next steps are investigations
for a qualified geologist to consider, never instructions to act.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from decision_engine.config import CRITERIA
from decision_engine.scoring import (
    HUMAN_REVIEW_STATEMENT, TIER_LOW, TIER_PRIORITY, TIER_PROMISING, TIER_REVIEW,
)

CRITERION_LABELS = {
    "geological_potential":   "Geological potential",
    "resource_quality":       "Resource quality",
    "resource_confidence":    "Resource confidence",
    "production_supply_risk": "Production/supply risk",
}

# Suggested next investigation by tier and exploration stage (review-gated).
NEXT_STEPS = {
    TIER_PRIORITY: {
        "Greenfield":        "Propose detailed geological mapping and ground geophysics for expert review.",
        "Prospect":          "Propose detailed geophysical survey and systematic sampling for expert review.",
        "Scout Drilling":    "Propose review of scout drilling results to assess whether infill drilling is justified.",
        "Advanced Drilling": "Propose an independent resource estimation study for expert review.",
        "Pre-feasibility":   "Propose independent verification of resource and pre-feasibility inputs.",
    },
    TIER_PROMISING: {
        "Greenfield":        "Propose reconnaissance mapping and soil geochemistry.",
        "Prospect":          "Propose reconnaissance geophysics and soil geochemistry.",
        "Scout Drilling":    "Propose additional geochemical sampling to reduce uncertainty.",
        "Advanced Drilling": "Propose targeted data collection to reduce resource uncertainty.",
        "Pre-feasibility":   "Propose review of data gaps limiting resource confidence.",
    },
}
DEFAULT_LOW_STEP = "Monitor; reassess when new field data become available."
REVIEW_STEP = "Hold — resolve the flagged evidence issues with a geologist before any further ranking use."


def _rec(rec_id: str, rtype: str, text: str, evidence: dict, target_id: str | None = None) -> dict:
    return {
        "id": rec_id,
        "type": rtype,
        "location_id": target_id,
        "text": text,
        "evidence": evidence,
        "requires_human_review": True,
        "drilling_authorised": False,
        "review_statement": HUMAN_REVIEW_STATEMENT,
    }


def _next_step(target: dict) -> str:
    tier = target["final_tier"]
    if tier == TIER_REVIEW:
        return REVIEW_STEP
    if tier == TIER_LOW:
        return DEFAULT_LOW_STEP
    return NEXT_STEPS.get(tier, {}).get(target["exploration_stage"], DEFAULT_LOW_STEP)


def target_card(target: dict) -> dict:
    bd = target["score_breakdown"]
    ev = target["evidence"]
    pr = target["production_risk"]
    contribs = {c: bd[c]["contribution_points"] for c in CRITERIA}
    strongest = max(contribs, key=contribs.get)
    weakest = min(contribs, key=lambda c: bd[c]["normalised"])

    lines = [
        f"Rank {target['rank']}: {target['location_id']} ({target['geological_zone']}, "
        f"{target['rock_type']}, {target['exploration_stage']}) — strategic priority "
        f"{target['strategic_priority_score']:.1f}/100, tier {target['final_tier']}.",
        "Score contributions: " + "; ".join(
            f"{CRITERION_LABELS[c]} {bd[c]['normalised']:.2f} × {bd[c]['weight']:.2f} = "
            f"{bd[c]['contribution_points']:.1f} pts" for c in CRITERIA) + ".",
        f"Geological prospectivity (geology only): {target['geological_prospectivity_score']:.1f}/100 "
        f"(prospectivity {ev['prospectivity_score']:.1f}, zone score {ev['zone_geological_score']}, "
        f"rock potential rank {ev['rock_mn_potential_rank']}).",
        f"Resource: Mn grade {ev['manganese_grade_pct']:.2f}%, contained Mn {ev['contained_mn_Mt']:.3f} Mt, "
        f"{ev['resource_category']} (uncertainty {ev['resource_uncertainty_pct']:.1f}%).",
        f"Production risk (reported separately): {pr.get('risk_level')} — agent risk score "
        f"{pr.get('agent_risk_score', 0):.1f} = supply shortage {pr.get('supply_shortage_points', 0):.1f} + "
        f"operational/data {pr.get('operational_data_risk_points', 0):.1f} pts; supply gap "
        f"{pr.get('supply_gap_kt_yr', 0):.1f} kt/yr.",
        f"Strongest driver: {CRITERION_LABELS[strongest]}. Weakest criterion: {CRITERION_LABELS[weakest]}.",
    ]
    if ev["manganese_grade_pct"] < 35.0:
        lines.append("Mn grade is below the 35% high-grade threshold used by the Stage 3 agents.")
    if target["gating_reasons"]:
        lines.append("Review flags: " + " ".join(target["gating_reasons"]))
    lines.append(f"Suggested next investigation (subject to review): {_next_step(target)}")
    lines.append(HUMAN_REVIEW_STATEMENT)

    return {
        "rank": target["rank"],
        "location_id": target["location_id"],
        "final_tier": target["final_tier"],
        "strategic_priority_score": target["strategic_priority_score"],
        "geological_prospectivity_score": target["geological_prospectivity_score"],
        "suggested_next_investigation": _next_step(target),
        "strongest_driver": strongest,
        "weakest_criterion": weakest,
        "explanation": " ".join(lines),
        "evidence": {
            "score_contributions": contribs,
            "manganese_grade_pct": ev["manganese_grade_pct"],
            "prospectivity_score": ev["prospectivity_score"],
            "contained_mn_Mt": ev["contained_mn_Mt"],
            "resource_category": ev["resource_category"],
            "resource_uncertainty_pct": ev["resource_uncertainty_pct"],
            "risk_level": pr.get("risk_level"),
            "supply_gap_kt_yr": pr.get("supply_gap_kt_yr"),
        },
        "requires_human_review": True,
        "drilling_authorised": False,
        "review_statement": HUMAN_REVIEW_STATEMENT,
    }


def build_recommendations(targets, uncertainty, risk_report, sensitivity, stage4_comparison,
                          geological, resource, config) -> dict:
    n = config.top_n_recommendations
    cards = [target_card(t) for t in targets[:n]]
    portfolio = []

    # Zone-level: mean strategic score per zone
    zone_scores = defaultdict(list)
    for t in targets:
        zone_scores[t["geological_zone"]].append(t["strategic_priority_score"])
    zone_means = {z: float(np.mean(v)) for z, v in zone_scores.items()}
    best_zone = max(zone_means, key=zone_means.get)
    top_n_zone_count = sum(1 for t in targets[:n] if t["geological_zone"] == best_zone)
    portfolio.append(_rec(
        "P1", "zone_focus",
        f"{best_zone} has the highest mean strategic priority ({zone_means[best_zone]:.1f}/100) "
        f"and holds {top_n_zone_count} of the top {n} targets; consider it for focused review.",
        {"zone_mean_strategic_priority": {z: round(v, 2) for z, v in sorted(zone_means.items())},
         "geological_agent_top_zone": (geological.get("zone_ranking") or [{}])[0].get("zone")},
    ))

    # Tier counts
    tiers = defaultdict(int)
    for t in targets:
        tiers[t["final_tier"]] += 1
    portfolio.append(_rec(
        "P2", "tier_summary",
        f"Tier distribution: {tiers.get(TIER_PRIORITY, 0)} PRIORITY, {tiers.get(TIER_PROMISING, 0)} PROMISING, "
        f"{tiers.get(TIER_LOW, 0)} LOW_PRIORITY, {tiers.get(TIER_REVIEW, 0)} REVIEW_REQUIRED "
        f"(thresholds {config.priority_threshold:.0f}/{config.promising_threshold:.0f}, experimental).",
        {"tier_counts": dict(tiers)},
    ))

    # Grade evidence
    econ = resource.get("portfolio_summary", {}).get("economic_prospects_count", 0)
    max_grade = max(t["evidence"]["manganese_grade_pct"] for t in targets)
    if econ == 0:
        portfolio.append(_rec(
            "P3", "grade_evidence",
            f"No location meets the Stage 3 economic-grade criterion (≥35% Mn); maximum grade is "
            f"{max_grade:.2f}%. Rankings express relative potential only, not economic viability.",
            {"economic_prospects_count": econ, "max_manganese_grade_pct": max_grade},
        ))
    else:
        portfolio.append(_rec(
            "P3", "grade_evidence",
            f"{econ} location(s) meet the Stage 3 economic-grade criterion; independent resource "
            "estimation is suggested for expert consideration.",
            {"economic_prospects_count": econ, "max_manganese_grade_pct": max_grade},
        ))

    # Uncertainty
    inf_share = uncertainty["portfolio"]["inferred_share_of_contained_mn_pct"]
    portfolio.append(_rec(
        "P4", "resource_uncertainty",
        f"{inf_share:.1f}% of portfolio contained Mn is in Inferred resources; contained Mn range "
        f"{uncertainty['portfolio']['total_contained_mn_low_Mt']:.1f}–"
        f"{uncertainty['portfolio']['total_contained_mn_high_Mt']:.1f} Mt. "
        "Prioritise data collection that reduces uncertainty at top-ranked Inferred sites.",
        {"inferred_share_pct": inf_share, "portfolio": uncertainty["portfolio"]},
    ))

    # Production risk
    hot = risk_report["high_priority_high_risk_targets"]
    portfolio.append(_rec(
        "P5", "production_risk",
        f"{len(hot)} target(s) score ≥ {config.promising_threshold:.0f} while carrying CRITICAL/HIGH supply risk. "
        + risk_report["interpretation"]["effect_on_strategic_priority"],
        {"count": len(hot), "location_ids": [h["location_id"] for h in hot[:20]],
         "risk_level_counts": risk_report["risk_level_counts"]},
    ))

    # Robustness
    rob = sensitivity["weights"]["robustness"]
    portfolio.append(_rec(
        "P6", "ranking_robustness",
        f"Ranking robustness to ±{int(config.sensitivity_perturbation * 100)}% weight changes is {rob} "
        f"(min Spearman {sensitivity['weights']['min_spearman']:.3f}, min top-10 overlap "
        f"{sensitivity['weights']['min_top10_overlap']}/10). Weights are experimental and need expert calibration.",
        {"weight_sensitivity_summary": {k: v for k, v in sensitivity["weights"].items() if k != "runs"}},
    ))

    if stage4_comparison.get("available"):
        portfolio.append(_rec(
            "P7", "stage4_comparison",
            f"Stage 5 vs Stage 4 ranking: Spearman {stage4_comparison['spearman_rank_correlation']:.3f}, "
            f"top-10 overlap {stage4_comparison['top10_overlap']}/10. Differences reflect methodology "
            "changes listed in the comparison section.",
            {k: v for k, v in stage4_comparison.items() if k != "differences_explained"},
        ))

    review_items = [
        _rec(f"R{i}", "review_required",
             f"{t['location_id']} flagged REVIEW_REQUIRED: {' '.join(t['gating_reasons'])}",
             {"gating_reasons": t["gating_reasons"], "score_tier": t["score_tier"]},
             t["location_id"])
        for i, t in enumerate([t for t in targets if t["final_tier"] == TIER_REVIEW], 1)
    ]

    return {
        "target_recommendations": cards,
        "portfolio_recommendations": portfolio,
        "review_required_items": review_items,
        "human_review_policy": HUMAN_REVIEW_STATEMENT,
    }
