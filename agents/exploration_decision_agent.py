"""
agents/exploration_decision_agent.py
======================================
Agent 5 — Exploration Decision Agent

Synthesises the outputs of the Geological Analysis, Resource Assessment, and
Production Risk agents to rank exploration locations and recommend next steps.

Ranking is entirely deterministic — based on a weighted composite score of:
  - Geological prospectivity    (40 %)
  - Resource quality            (35 %)
  - Supply risk (inverted)      (25 %)

No LLM is used. All calculations are transparent Python arithmetic.

SAFETY CLAUSE: Drilling authorisation is NOT granted by this system.
All recommendations require human geological review before any field action.
"""

import logging
from typing import Optional

import numpy as np
import pandas as pd

from agents.base_agent import BaseAgent, AgentError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Decision weights
# ---------------------------------------------------------------------------
WEIGHTS = {
    "prospectivity":  0.40,
    "resource":       0.35,
    "supply_risk":    0.25,   # inverted: low risk → higher decision score
}

# Decision thresholds on composite score (0–100)
TIER_1_THRESHOLD = 65.0   # Priority — recommend advanced investigation
TIER_2_THRESHOLD = 40.0   # Promising — recommend further geophysics
# Below 40: Low priority

# Minimum records to give a meaningful ranking
MIN_RECORDS = 1


class ExplorationDecisionAgent(BaseAgent):
    """
    Ranks and classifies exploration locations for decision support.

    Outputs dict keys:
      ranked_locations   : list[dict]  — all locations with composite scores
      tier1_locations    : list[dict]  — Priority (score >= 65)
      tier2_locations    : list[dict]  — Promising (40 <= score < 65)
      low_priority_locs  : list[dict]  — Score < 40
      top_10             : list[dict]  — Top 10 ranked locations
      decision_summary   : dict        — portfolio-level decision summary
      safety_note        : str         — mandatory human-review disclaimer
    """

    def __init__(self):
        super().__init__(name="Exploration Decision Agent", critical=False)

    # ------------------------------------------------------------------
    # REAL_BHARVELI mode (additive; the simulated _run() below is unchanged)
    # ------------------------------------------------------------------
    def _run_real(self, inputs: dict) -> dict:
        """
        Rank validated real targets with the documented weighted scoring of
        decision_engine/real_mode.py (supported evidence only). Requires the Geological
        Analysis outputs (dependency); resource and production evidence are recorded as
        unavailable and are never used as if known.
        """
        from agents.base_agent import AgentError
        from decision_engine.real_mode import (CRITERIA_EXPLAINED, NOT_USED, SAFETY, SCENARIOS, TIER_RULES,
                                               rank_targets)
        val = inputs.get("validation_outputs") or {}
        geo = inputs.get("geological_analysis_outputs") or {}
        res = inputs.get("resource_assessment_outputs") or {}
        targets = val.get("validated_targets") or []
        if not targets:
            raise AgentError("Dependency not met: no validated targets from the Data Validation Agent.")
        if not geo.get("target_analyses"):
            raise AgentError("Dependency not met: Geological Analysis outputs unavailable — targets are not ranked "
                             "without geological analysis.")
        geo_by = {g["target_id"]: g for g in geo["target_analyses"]}
        weights = SCENARIOS["baseline"]
        ranked = rank_targets(targets, weights)
        n = len(ranked)
        for r in ranked:
            g = geo_by.get(r["target_id"], {})
            r["decision_tier"] = ("TIER_1_FOLLOW_UP" if r["rank"] <= 5 else
                                  "TIER_2_FOLLOW_UP" if r["rank"] <= 10 else "TIER_3_LOW_RELATIVE_EVIDENCE")
            r["structural_support"] = g.get("structural_support")
            r["geological_cautions"] = g.get("cautions", [])
            top_c = max(r["contributions"].items(), key=lambda kv: kv[1])[0] if r["contributions"] else None
            r["explanation"] = (f"Rank {r['rank']}/{n}, composite {r['composite_score']:.4f}. Largest contribution: "
                                f"{top_c}. Resource evidence (grade/tonnage) unavailable and not used.")
            r["resource_status"] = (res.get("assessment_status") or "NOT_ASSESSED")
            r["review_status"] = "PENDING_HUMAN_REVIEW"
            r["drilling_authorised"] = False
        tiers = {}
        for r in ranked:
            tiers[r["decision_tier"]] = tiers.get(r["decision_tier"], 0) + 1
        return {
            "data_mode": "REAL_BHARVELI",
            "ranked_targets": ranked,
            "top_5": ranked[:5],
            "decision_summary": {"n_targets": n, "tier_counts": tiers, "top_target": ranked[0]["target_id"],
                                 "priority_count": tiers.get("TIER_1_FOLLOW_UP", 0),
                                 "promising_count": tiers.get("TIER_2_FOLLOW_UP", 0)},
            "scoring_method": {"weights": weights, "criteria": CRITERIA_EXPLAINED, "tier_rules": TIER_RULES,
                               "formula": "composite = Σ weight × criterion (weights re-normalised over available criteria)",
                               "module": "decision_engine/real_mode.py"},
            "evidence_not_used": list(NOT_USED),
            "resource_evidence_used": False,
            "safety_note": SAFETY,
            "agent_status": "SUCCESS",
            "agent_warnings": ["Ranking uses relative evidence only; grade/tonnage unavailable."],
        }

    def _run(self, inputs: dict) -> dict:
        df              = self._get_df(inputs)
        geo_outputs     = inputs.get("geological_analysis_outputs", {})
        resource_outputs = inputs.get("resource_assessment_outputs", {})
        risk_outputs    = inputs.get("production_risk_outputs", {})

        # Build a merged working DataFrame
        merged = self._build_decision_df(df, geo_outputs, resource_outputs, risk_outputs)

        ranked    = self._rank_locations(merged)
        tier1     = [r for r in ranked if r["decision_tier"] == "PRIORITY"]
        tier2     = [r for r in ranked if r["decision_tier"] == "PROMISING"]
        low_prio  = [r for r in ranked if r["decision_tier"] == "LOW_PRIORITY"]
        top10     = ranked[:10]
        summary   = self._decision_summary(ranked, tier1, tier2, low_prio)

        self.logger.info(
            "Decision ranking: PRIORITY=%d PROMISING=%d LOW_PRIORITY=%d",
            len(tier1), len(tier2), len(low_prio),
        )

        return {
            "ranked_locations":  ranked,
            "tier1_locations":   tier1,
            "tier2_locations":   tier2,
            "low_priority_locs": low_prio,
            "top_10":            top10,
            "decision_summary":  summary,
            "safety_note": (
                "IMPORTANT: This system does NOT authorise drilling or any field activity. "
                "All recommendations are decision-support outputs only and require "
                "independent geological review by qualified professionals before action."
            ),
        }

    # ------------------------------------------------------------------
    def _get_df(self, inputs: dict) -> pd.DataFrame:
        if "dataframe" in inputs:
            return inputs["dataframe"].copy()
        if "dataset_path" in inputs:
            return pd.read_csv(inputs["dataset_path"])
        raise AgentError("No 'dataframe' or 'dataset_path' in inputs.")

    def _build_decision_df(
        self,
        df: pd.DataFrame,
        geo: dict,
        resource: dict,
        risk: dict,
    ) -> pd.DataFrame:
        """
        Merge upstream agent outputs into a flat DataFrame for scoring.
        Falls back to base dataset columns when upstream outputs are absent.
        """
        # Start with base dataset columns
        cols = ["location_id", "geological_zone", "exploration_stage",
                "manganese_grade_pct", "prospectivity_score",
                "estimated_tonnage_Mt", "resource_uncertainty_pct",
                "predicted_production_kt_yr", "expected_demand_kt_yr",
                "supply_risk_flag"]
        available_cols = [c for c in cols if c in df.columns]
        merged = df[available_cols].copy()

        # Coerce numerics
        for col in ["manganese_grade_pct", "prospectivity_score", "estimated_tonnage_Mt",
                    "resource_uncertainty_pct", "predicted_production_kt_yr",
                    "expected_demand_kt_yr"]:
            if col in merged.columns:
                merged[col] = pd.to_numeric(merged[col], errors="coerce")

        # Merge contained_mn_Mt from resource assessments if available
        if "location_assessments" in resource:
            res_df = pd.DataFrame(resource["location_assessments"])[
                ["location_id", "contained_mn_Mt", "resource_category",
                 "economic_potential", "adjusted_tonnage_Mt"]
            ]
            merged = merged.merge(res_df, on="location_id", how="left")

        # Merge risk_score from production risk if available
        if "location_risks" in risk:
            risk_df = pd.DataFrame(risk["location_risks"])[
                ["location_id", "risk_score", "risk_level", "supply_gap_kt_yr"]
            ]
            merged = merged.merge(risk_df, on="location_id", how="left")

        return merged

    def _rank_locations(self, df: pd.DataFrame) -> list:
        """Score and rank every location."""
        results = []

        # Normalisation bounds
        prosp_max  = max(df["prospectivity_score"].max(), 1.0) if "prospectivity_score" in df.columns else 100.0
        grade_max  = max(df["manganese_grade_pct"].max(), 1.0) if "manganese_grade_pct" in df.columns else 60.0
        ton_max    = max(df["estimated_tonnage_Mt"].max(), 0.001) if "estimated_tonnage_Mt" in df.columns else 100.0
        risk_max   = max(df["risk_score"].max(), 1.0) if "risk_score" in df.columns else 100.0

        for _, row in df.iterrows():
            # ── Prospectivity score component ─────────────────────────
            prosp = float(row.get("prospectivity_score", 50) or 50)
            prosp_norm = prosp / prosp_max

            # ── Resource score component ───────────────────────────────
            grade  = float(row.get("manganese_grade_pct", 20) or 20)
            tonnage = float(row.get("estimated_tonnage_Mt", 1) or 1)
            unc    = float(row.get("resource_uncertainty_pct", 50) or 50)
            grade_norm   = grade / grade_max
            tonnage_norm = min(tonnage / ton_max, 1.0)
            unc_penalty  = unc / 100.0
            resource_norm = (0.6 * grade_norm + 0.4 * tonnage_norm) * (1 - 0.3 * unc_penalty)

            # ── Risk score component (inverted) ───────────────────────
            risk_score = float(row.get("risk_score", 50) or 50)
            risk_norm  = 1.0 - (risk_score / 100.0)   # invert: low risk → higher score

            # ── Composite decision score ───────────────────────────────
            decision_score = (
                WEIGHTS["prospectivity"] * prosp_norm +
                WEIGHTS["resource"]      * resource_norm +
                WEIGHTS["supply_risk"]   * risk_norm
            ) * 100.0
            decision_score = round(decision_score, 3)

            # ── Tier classification ────────────────────────────────────
            if decision_score >= TIER_1_THRESHOLD:
                tier = "PRIORITY"
            elif decision_score >= TIER_2_THRESHOLD:
                tier = "PROMISING"
            else:
                tier = "LOW_PRIORITY"

            # ── Recommended action ─────────────────────────────────────
            action = self._recommended_action(
                tier, str(row.get("exploration_stage", "")), decision_score
            )

            results.append({
                "location_id":              str(row.get("location_id", "")),
                "geological_zone":          str(row.get("geological_zone", "")),
                "exploration_stage":        str(row.get("exploration_stage", "")),
                "decision_score":           decision_score,
                "decision_tier":            tier,
                "prospectivity_score":      round(prosp, 3),
                "manganese_grade_pct":      round(grade, 3),
                "estimated_tonnage_Mt":     round(tonnage, 3),
                "resource_uncertainty_pct": round(unc, 3),
                "risk_level":              str(row.get("risk_level", "UNKNOWN")),
                "contained_mn_Mt":         round(float(row.get("contained_mn_Mt", 0) or 0), 6),
                "recommended_action":       action,
            })

        # Sort by decision_score descending and assign rank
        results.sort(key=lambda r: r["decision_score"], reverse=True)
        for i, r in enumerate(results):
            r["rank"] = i + 1
        return results

    def _recommended_action(self, tier: str, stage: str, score: float) -> str:
        """Determine the recommended next action based on tier and exploration stage."""
        if tier == "PRIORITY":
            if stage in ("Greenfield", "Prospect"):
                return "Commission detailed geophysical survey before any drilling decision."
            elif stage == "Scout Drilling":
                return "Review scout drilling results; plan infill drilling programme (subject to geological review)."
            elif stage in ("Advanced Drilling", "Pre-feasibility"):
                return "Advance to resource estimation study; geological expert sign-off required."
        elif tier == "PROMISING":
            if stage in ("Greenfield", "Prospect"):
                return "Conduct reconnaissance geophysics and soil geochemistry."
            else:
                return "Continue exploration; collect additional geochemical samples."
        return "Low priority — monitor and reassess when new data are available."

    def _decision_summary(
        self, ranked: list, tier1: list, tier2: list, low_prio: list
    ) -> dict:
        if not ranked:
            return {}
        scores = [r["decision_score"] for r in ranked]
        return {
            "total_ranked":        len(ranked),
            "priority_count":      len(tier1),
            "promising_count":     len(tier2),
            "low_priority_count":  len(low_prio),
            "mean_decision_score": round(np.mean(scores), 3),
            "max_decision_score":  round(max(scores), 3),
            "top_location_id":     ranked[0]["location_id"] if ranked else None,
            "top_location_zone":   ranked[0]["geological_zone"] if ranked else None,
        }
