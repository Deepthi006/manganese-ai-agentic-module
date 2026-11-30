"""
decision_engine/scoring.py
===========================
Stage 5 — Transparent multi-criteria scoring.

For every location the engine computes:

  geological_prospectivity_score (0–100)
      Geological evidence ONLY. Production / supply risk never enters it.

  production risk decomposition (reported independently)
      The Production Risk Agent's risk_score is split, using the agent's own
      constants (agents.production_risk_agent.RISK_WEIGHTS / STAGE_RISK), into
        supply_shortage_points       = 100 × 0.40 × gap_score
        operational_data_risk_points = 100 × (0.30 × uncertainty/100 + 0.30 × stage_risk)
      so that risk_score = supply_shortage_points + operational_data_risk_points.

  strategic_priority_score (0–100)
      Σ weight_c × criterion_c × 100 over the four criteria. A full breakdown
      (raw inputs, normalised value, weight, contribution in points) is kept.

All weights are INITIAL EXPERIMENTAL WEIGHTS (see config.py).
No missing evidence is invented: a missing sub-component is excluded, the
remaining sub-weights are re-normalised, and the target is flagged for review.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from agents.production_risk_agent import RISK_WEIGHTS as AGENT_RISK_WEIGHTS
from agents.production_risk_agent import STAGE_RISK as AGENT_STAGE_RISK

from decision_engine.config import CRITERIA, DecisionConfig
from decision_engine.inputs import DecisionInputs

AGENT_DEFAULT_STAGE_RISK = 0.6   # same fallback the agent uses for unknown stages

HUMAN_REVIEW_STATEMENT = (
    "Mandatory human geological review required. This output is decision support "
    "only; drilling or any field activity is NOT authorised by this system."
)

TIER_PRIORITY  = "PRIORITY"
TIER_PROMISING = "PROMISING"
TIER_LOW       = "LOW_PRIORITY"
TIER_REVIEW    = "REVIEW_REQUIRED"


def _clip01(x: float) -> float:
    return float(min(max(x, 0.0), 1.0))


def _is_missing(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def _weighted(components: dict, weights: dict) -> tuple[float, dict, list]:
    """
    Combine available sub-components with re-normalised weights.
    components: name -> normalised value (0–1) or None if evidence missing.
    Returns (value, effective_weights, missing_names).
    """
    available = {k: v for k, v in components.items() if not _is_missing(v)}
    missing = [k for k in components if k not in available]
    w_total = sum(weights[k] for k in available)
    if not available or w_total <= 0:
        return 0.0, {k: 0.0 for k in components}, missing
    eff = {k: (weights[k] / w_total if k in available else 0.0) for k in components}
    value = sum(eff[k] * available[k] for k in available)
    return _clip01(value), eff, missing


# ---------------------------------------------------------------------------
# Production-risk decomposition (uses the agent's own formula constants)
# ---------------------------------------------------------------------------
def decompose_risk(risk_score: float, uncertainty_pct: float, stage: str) -> dict:
    """
    Split the Production Risk Agent's blended risk_score into supply-shortage
    and operational/data-risk parts.
    """
    w_gap   = AGENT_RISK_WEIGHTS["gap_score"]
    w_unc   = AGENT_RISK_WEIGHTS["uncertainty_score"]
    w_stage = AGENT_RISK_WEIGHTS["exploration_stage_score"]
    stage_risk = AGENT_STAGE_RISK.get(stage, AGENT_DEFAULT_STAGE_RISK)

    op_points = 100.0 * (w_unc * uncertainty_pct / 100.0 + w_stage * stage_risk)
    shortage_points = max(float(risk_score) - op_points, 0.0)   # residual = gap part
    gap_score = _clip01(shortage_points / (100.0 * w_gap)) if w_gap > 0 else 0.0
    op_norm = _clip01(op_points / (100.0 * (w_unc + w_stage)))

    return {
        "agent_risk_score":             round(float(risk_score), 3),
        "supply_shortage_points":       round(shortage_points, 3),
        "operational_data_risk_points": round(op_points, 3),
        "supply_shortage_severity":     round(gap_score, 4),   # 0–1
        "operational_data_risk":        round(op_norm, 4),     # 0–1
        "stage_risk_factor":            stage_risk,
        "agent_weights": {"gap": w_gap, "uncertainty": w_unc, "stage": w_stage},
    }


def production_risk_criterion(decomp: dict, effect: str) -> tuple[float, dict]:
    """
    Convert the decomposed risk into the 0–1 production_supply_risk criterion
    (higher = more strategically favourable).

      operational/data risk : always inverted (higher risk → lower priority)
      supply shortage       : 'increase' → shortage raises priority
                              'decrease' → shortage lowers priority (Stage 4 behaviour)
                              'neutral'  → shortage ignored
    The two parts are blended with the agent's own relative weights (0.40 : 0.60).
    """
    w = decomp["agent_weights"]
    share_gap = w["gap"] / (w["gap"] + w["uncertainty"] + w["stage"])
    share_op = 1.0 - share_gap
    shortage = decomp["supply_shortage_severity"]
    op_term = 1.0 - decomp["operational_data_risk"]

    if effect == "increase":
        shortage_term = shortage
    elif effect == "decrease":
        shortage_term = 1.0 - shortage
    else:  # neutral
        shortage_term = None

    if shortage_term is None:
        value = op_term
        parts = {"operational_data_term": round(op_term, 4), "operational_data_share": 1.0,
                 "supply_shortage_term": None, "supply_shortage_share": 0.0}
    else:
        value = share_gap * shortage_term + share_op * op_term
        parts = {"operational_data_term": round(op_term, 4), "operational_data_share": round(share_op, 4),
                 "supply_shortage_term": round(shortage_term, 4), "supply_shortage_share": round(share_gap, 4)}
    parts["supply_shortage_effect"] = effect
    return _clip01(value), parts


def supply_effect_explanation(effect: str) -> str:
    if effect == "increase":
        return ("Supply shortage (demand > predicted production) is treated as STRATEGIC NEED: "
                "a larger shortage raises strategic priority because new supply here closes a gap. "
                "Operational/data risk (resource uncertainty, early exploration stage) lowers priority.")
    if effect == "decrease":
        return ("Supply shortage is treated as RISK: a larger shortage lowers strategic priority "
                "(equivalent to the Stage 4 Exploration Decision Agent). Operational/data risk also "
                "lowers priority.")
    return ("Supply shortage is reported but does NOT affect strategic priority. "
            "Only operational/data risk (uncertainty, stage) lowers priority.")


# ---------------------------------------------------------------------------
# Lookups from Geological Analysis Agent outputs
# ---------------------------------------------------------------------------
def _zone_lookup(geological: dict) -> dict:
    return {z["zone"]: z for z in geological.get("zone_ranking", []) if "zone" in z}


def _rock_lookup(geological: dict) -> dict:
    return geological.get("rock_type_summary", {}) or {}


# ---------------------------------------------------------------------------
# Main scoring
# ---------------------------------------------------------------------------
def score_locations(inputs: DecisionInputs, config: DecisionConfig) -> list[dict]:
    """Score, tier and rank every location. Returns list of target dicts (ranked)."""
    config.validate()
    zones = _zone_lookup(inputs.geological)
    rocks = _rock_lookup(inputs.geological)
    anomalies = set(inputs.geological.get("anomalous_records", []) or [])
    b = config.bounds
    g_lo, g_hi = b["manganese_grade_pct"]
    cap = b["contained_mn_cap_Mt"]
    r_lo, r_hi = b["rock_rank"]
    p_lo, p_hi = b["prospectivity_score"]
    z_lo, z_hi = b["zone_geological_score"]

    targets = []
    for row in inputs.locations.to_dict(orient="records"):
        loc_id = row["location_id"]
        missing_evidence = []

        # ── 1. Geological prospectivity (geology only) ───────────────────
        prosp = row.get("prospectivity_score")
        zone = zones.get(row.get("geological_zone"))
        zone_score = zone.get("geological_score") if zone else None
        rock = rocks.get(row.get("rock_type"))
        rock_rank = rock.get("mn_potential_rank") if rock else None
        if rock_rank is not None and not (r_lo <= rock_rank <= r_hi):
            rock_rank = None   # agent returns 99 for unknown rock types

        geo_components = {
            "prospectivity_score":   None if _is_missing(prosp) else _clip01((prosp - p_lo) / (p_hi - p_lo)),
            "zone_geological_score": None if _is_missing(zone_score) else _clip01((zone_score - z_lo) / (z_hi - z_lo)),
            "rock_mn_potential":     None if rock_rank is None else _clip01(1 - (rock_rank - r_lo) / (r_hi - r_lo)),
        }
        geo_value, geo_eff, geo_missing = _weighted(geo_components, config.geology_subweights)
        missing_evidence += [f"geology:{m}" for m in geo_missing]

        # ── 2. Resource quality ─────────────────────────────────────────
        grade = row.get("manganese_grade_pct")
        cmn = row.get("contained_mn_Mt")
        res_components = {
            "grade":        None if _is_missing(grade) else _clip01((grade - g_lo) / (g_hi - g_lo)),
            "contained_mn": None if _is_missing(cmn) else _clip01(math.log1p(max(cmn, 0.0)) / math.log1p(cap)),
        }
        res_value, res_eff, res_missing = _weighted(res_components, config.resource_subweights)
        missing_evidence += [f"resource:{m}" for m in res_missing]

        # ── 3. Resource confidence ──────────────────────────────────────
        unc = row.get("resource_uncertainty_pct")
        conf_factor = row.get("confidence_factor")
        conf_components = {
            "certainty":        None if _is_missing(unc) else _clip01(1 - unc / 100.0),
            "stage_confidence": None if _is_missing(conf_factor) else _clip01(conf_factor),
        }
        conf_value, conf_eff, conf_missing = _weighted(conf_components, config.confidence_subweights)
        missing_evidence += [f"confidence:{m}" for m in conf_missing]

        # ── 4. Production / supply risk (decomposed, reported independently) ──
        rs = row.get("risk_score")
        if _is_missing(rs) or _is_missing(unc):
            decomp = None
            risk_value, risk_parts = 0.0, {"supply_shortage_effect": config.supply_shortage_effect}
            missing_evidence.append("risk:risk_score")
        else:
            decomp = decompose_risk(rs, unc, str(row.get("exploration_stage")))
            risk_value, risk_parts = production_risk_criterion(decomp, config.supply_shortage_effect)

        criteria_values = {
            "geological_potential":   geo_value,
            "resource_quality":       res_value,
            "resource_confidence":    conf_value,
            "production_supply_risk": risk_value,
        }
        breakdown = {}
        total = 0.0
        for c in CRITERIA:
            w = config.criterion_weights[c]
            pts = w * criteria_values[c] * 100.0
            total += pts
            breakdown[c] = {"normalised": round(criteria_values[c], 4), "weight": w,
                            "contribution_points": round(pts, 3)}
        breakdown["geological_potential"]["components"] = {k: (None if v is None else round(v, 4)) for k, v in geo_components.items()}
        breakdown["geological_potential"]["effective_subweights"] = {k: round(v, 4) for k, v in geo_eff.items()}
        breakdown["resource_quality"]["components"] = {k: (None if v is None else round(v, 4)) for k, v in res_components.items()}
        breakdown["resource_quality"]["effective_subweights"] = {k: round(v, 4) for k, v in res_eff.items()}
        breakdown["resource_confidence"]["components"] = {k: (None if v is None else round(v, 4)) for k, v in conf_components.items()}
        breakdown["resource_confidence"]["effective_subweights"] = {k: round(v, 4) for k, v in conf_eff.items()}
        breakdown["production_supply_risk"]["components"] = risk_parts

        strategic = round(total, 3)
        geo_score = round(geo_value * 100.0, 3)

        # ── Tier + gating ───────────────────────────────────────────────
        if strategic >= config.priority_threshold:
            score_tier = TIER_PRIORITY
        elif strategic >= config.promising_threshold:
            score_tier = TIER_PROMISING
        else:
            score_tier = TIER_LOW

        gating = []
        if loc_id in anomalies:
            gating.append("Flagged as geologically anomalous by the Geological Analysis Agent.")
        if (score_tier == TIER_PRIORITY and row.get("resource_category") == "Inferred"
                and not _is_missing(unc) and unc > config.gating_max_uncertainty_for_priority):
            gating.append(
                f"Inferred resource with uncertainty {unc:.1f}% > "
                f"{config.gating_max_uncertainty_for_priority:.0f}% cannot be PRIORITY."
            )
        if missing_evidence:
            gating.append(f"Missing evidence: {', '.join(missing_evidence)}.")
        final_tier = TIER_REVIEW if gating else score_tier

        targets.append({
            "location_id":       loc_id,
            "geological_zone":   row.get("geological_zone"),
            "rock_type":         row.get("rock_type"),
            "exploration_stage": row.get("exploration_stage"),
            "geological_prospectivity_score": geo_score,
            "strategic_priority_score":       strategic,
            "score_tier":   score_tier,
            "final_tier":   final_tier,
            "gating_reasons": gating,
            "missing_evidence": missing_evidence,
            "score_breakdown": breakdown,
            "production_risk": {
                **(decomp or {}),
                "risk_level":              row.get("risk_level"),
                "supply_gap_kt_yr":        row.get("supply_gap_kt_yr"),
                "supply_surplus_kt_yr":    row.get("supply_surplus_kt_yr"),
                "production_coverage_pct": row.get("production_coverage_pct"),
            },
            "evidence": {
                "manganese_grade_pct":      grade,
                "prospectivity_score":      prosp,
                "zone_geological_score":    zone_score,
                "rock_mn_potential_rank":   rock_rank,
                "estimated_tonnage_Mt":     row.get("estimated_tonnage_Mt"),
                "contained_mn_Mt":          cmn,
                "adjusted_tonnage_Mt":      row.get("adjusted_tonnage_Mt"),
                "resource_uncertainty_pct": unc,
                "resource_category":        row.get("resource_category"),
                "confidence_factor":        conf_factor,
                "economic_potential":       bool(row.get("economic_potential")),
                "predicted_production_kt_yr": row.get("predicted_production_kt_yr"),
                "expected_demand_kt_yr":    row.get("expected_demand_kt_yr"),
                "supply_risk_flag":         int(row.get("supply_risk_flag")),
                "data_source":              row.get("data_source"),
            },
            "human_review_required": True,
            "drilling_authorised":   False,
            "review_statement":      HUMAN_REVIEW_STATEMENT,
        })

    # Deterministic ranking: score desc, then location_id asc
    targets.sort(key=lambda t: (-t["strategic_priority_score"], t["location_id"]))
    for i, t in enumerate(targets, 1):
        t["rank"] = i
    geo_order = sorted(targets, key=lambda t: (-t["geological_prospectivity_score"], t["location_id"]))
    for i, t in enumerate(geo_order, 1):
        t["geological_rank"] = i
    return targets


def criteria_matrix(targets: list[dict]) -> pd.DataFrame:
    """Location × criterion matrix of normalised (0–1) values, for sensitivity analysis."""
    return pd.DataFrame(
        {c: [t["score_breakdown"][c]["normalised"] for t in targets] for c in CRITERIA},
        index=[t["location_id"] for t in targets],
    )


def totals_for_weights(matrix: pd.DataFrame, weights: dict) -> pd.Series:
    """Strategic priority totals (0–100) for an arbitrary set of criterion weights."""
    w = np.array([weights[c] for c in CRITERIA])
    return pd.Series(matrix[list(CRITERIA)].to_numpy() @ w * 100.0, index=matrix.index)
