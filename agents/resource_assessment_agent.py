"""
agents/resource_assessment_agent.py
=====================================
Agent 3 — Resource Assessment Agent

Estimates resource potential at each exploration location using:
  - Manganese grade × estimated tonnage → contained metal content
  - Resource confidence classification (JORC-inspired, simulated)
  - Uncertainty-adjusted tonnage
  - Total resource portfolio metrics

All calculations are deterministic Python arithmetic — no LLM.

DISCLAIMER: Resource categories are simulated classifications.
They are NOT JORC-compliant estimates and must not be used for
investment, regulatory, or mining feasibility decisions.
"""

import logging

import numpy as np
import pandas as pd

from agents.base_agent import BaseAgent, AgentError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Resource classification thresholds
# ---------------------------------------------------------------------------
# JORC-inspired (simulated) confidence classification
# based on resource_uncertainty_pct (lower % = higher confidence)
RESOURCE_CATEGORIES = {
    "Measured":   (0.0,  20.0),   # uncertainty < 20 %
    "Indicated":  (20.0, 45.0),   # 20–45 %
    "Inferred":   (45.0, 100.0),  # > 45 %
}

# Exploration stage weights for confidence adjustment
STAGE_CONFIDENCE = {
    "Pre-feasibility":  1.00,
    "Advanced Drilling": 0.85,
    "Scout Drilling":    0.65,
    "Prospect":          0.45,
    "Greenfield":        0.25,
}

# Mn grade thresholds for economic classification
GRADE_ECONOMIC_HIGH   = 35.0  # % — potentially economic
GRADE_ECONOMIC_MEDIUM = 20.0  # % — sub-economic, needs further work

# Manganese price proxy for value estimation (USD per tonne of Mn metal)
# NOTE: This is a demonstration constant — not a live market price.
MN_PRICE_USD_PER_TONNE = 1800  # USD / tonne of contained Mn metal


class ResourceAssessmentAgent(BaseAgent):
    """
    Estimates contained metal, classifies resources, and flags economic potential.

    Outputs dict keys:
      location_assessments   : list[dict]  — per-location resource data
      portfolio_summary      : dict        — aggregate portfolio metrics
      resource_category_counts : dict      — Measured/Indicated/Inferred counts
      top_locations          : list[dict]  — top 10 by contained Mn (Mt)
      economic_prospects     : list[str]   — location_ids with potential economic grade
      total_contained_mn_Mt  : float       — total Mn metal (million tonnes) in portfolio
      disclaimer             : str
    """

    def __init__(self):
        super().__init__(name="Resource Assessment Agent", critical=False)

    # ------------------------------------------------------------------
    # REAL_BHARVELI mode (additive; the simulated _run() below is unchanged)
    # ------------------------------------------------------------------
    DRILLING_DATA_CONTRACT = {
        "collar": ["hole_id", "easting", "northing", "elevation_m", "max_depth_m", "crs"],
        "survey": ["hole_id", "depth_m", "azimuth_deg", "dip_deg"],
        "assay": ["hole_id", "from_m", "to_m", "mn_pct", "fe_pct", "sio2_pct", "p_pct", "lab", "qaqc_batch"],
        "lithology": ["hole_id", "from_m", "to_m", "rock_code"],
        "density": ["hole_id", "from_m", "to_m", "bulk_density_t_m3"],
    }

    def _run_real(self, inputs: dict) -> dict:
        """
        Inspect the resource evidence that exists for each real target. No grade, tonnage or
        contained-metal estimate is produced, because the real data contain no assays, drillholes
        or density measurements. Status is PARTIAL by design.
        """
        from agents.geological_analysis_agent import GeologicalAnalysisAgent
        targets = GeologicalAnalysisAgent._real_targets(inputs)
        ctx = inputs.get("real_context") or {}
        reason = "No assays, drillholes or density data in the real Bharveli dataset."
        assessments = [{
            "target_id": t["target_id"],
            "manganese_grade_pct": None, "grade_status": "UNAVAILABLE",
            "estimated_tonnage_Mt": None, "tonnage_status": "UNAVAILABLE",
            "contained_mn_Mt": None,
            "resource_category": "NOT_CLASSIFIABLE",
            "surface_footprint_ha": t.get("area_ha"),
            "footprint_note": "Surface polygon area only — not a volume, not tonnage.",
            "reason": reason,
            "required_for_estimation": list(self.DRILLING_DATA_CONTRACT),
        } for t in targets]
        ref = ctx.get("resource_reference") or {}
        mine = ref.get("MOIL_Balaghat_Mine") or {}
        official = None
        if mine:
            official = {
                "label": "OFFICIAL DECLARED FIGURES FOR THE EXISTING MOIL BALAGHAT MINE — NOT estimates for any target",
                "reserves_t_2024_04_01": mine.get("reserves_t_2024_04_01"),
                "resources_t_2024_04_01": mine.get("resources_t_2024_04_01"),
                "lease_area_ha": mine.get("lease_area_ha"),
                "ore_grades_sold": mine.get("ore_grades_sold"),
                "source": mine.get("source"),
                "note": ref.get("_note"),
            }
        return {
            "data_mode": "REAL_BHARVELI",
            "assessment_status": "NOT_ESTIMABLE_FROM_AVAILABLE_DATA",
            "estimates_produced": False,
            "location_assessments": assessments,
            "total_contained_mn_Mt": None,
            "resource_category_counts": {"NOT_CLASSIFIABLE": len(assessments)},
            "available_evidence": ["target footprint area (ha)", "prospectivity score", "distance to known working"],
            "unavailable_evidence": {k: v for k, v in (inputs.get("unavailable_evidence") or {}).items()
                                     if k in ("manganese_grade_pct", "estimated_tonnage_Mt", "resource_category",
                                              "depth_to_ore_m", "iron_content_pct")},
            "official_reference_context": official,
            "future_drilling_integration": {
                "data_contract": self.DRILLING_DATA_CONTRACT,
                "workflow": ["QA/QC of assays (blanks, standards, duplicates)", "geological domaining",
                             "compositing", "variography", "block model + ordinary kriging",
                             "JORC / UNFC classification by a Competent Person"],
                "note": "When drilling tables matching this contract exist, this agent can be extended to estimate "
                        "grade and tonnage; until then it must report UNAVAILABLE.",
            },
            "disclaimer": "No grade, tonnage or reserve is estimated for the Bharveli targets. Prospectivity is not a resource.",
            "agent_status": "PARTIAL",
            "agent_warnings": ["Grade and tonnage UNAVAILABLE for all real targets (no drilling/assay data)."],
        }

    def _run(self, inputs: dict) -> dict:
        df = self._get_df(inputs)
        df = self._coerce_numerics(df)

        assessments = self._assess_locations(df)
        portfolio   = self._portfolio_summary(assessments)
        cat_counts  = self._category_counts(assessments)
        top10       = self._top_locations(assessments, n=10)
        economic    = self._economic_prospects(assessments)

        self.logger.info(
            "Resource assessment: %d locations | Total Mn %.3f Mt | Measured: %d",
            len(assessments),
            portfolio.get("total_contained_mn_Mt", 0),
            cat_counts.get("Measured", 0),
        )

        return {
            "location_assessments":    assessments,
            "portfolio_summary":       portfolio,
            "resource_category_counts": cat_counts,
            "top_locations":           top10,
            "economic_prospects":      economic,
            "total_contained_mn_Mt":   portfolio.get("total_contained_mn_Mt", 0.0),
            "disclaimer": (
                "Resource categories and tonnage estimates are based on SIMULATED data. "
                "They are NOT JORC-compliant and must not be used for investment decisions."
            ),
        }

    # ------------------------------------------------------------------
    def _get_df(self, inputs: dict) -> pd.DataFrame:
        if "dataframe" in inputs:
            return inputs["dataframe"].copy()
        if "dataset_path" in inputs:
            return pd.read_csv(inputs["dataset_path"])
        raise AgentError("No 'dataframe' or 'dataset_path' in inputs.")

    def _coerce_numerics(self, df: pd.DataFrame) -> pd.DataFrame:
        for col in ["manganese_grade_pct", "estimated_tonnage_Mt",
                    "resource_uncertainty_pct"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def _resource_category(self, uncertainty_pct: float) -> str:
        for cat, (lo, hi) in RESOURCE_CATEGORIES.items():
            if lo <= uncertainty_pct < hi:
                return cat
        return "Inferred"

    def _assess_locations(self, df: pd.DataFrame) -> list:
        """Compute per-location resource metrics."""
        results = []
        for _, row in df.iterrows():
            grade       = float(row.get("manganese_grade_pct", 0) or 0)
            tonnage     = float(row.get("estimated_tonnage_Mt", 0) or 0)
            uncertainty = float(row.get("resource_uncertainty_pct", 50) or 50)
            stage       = str(row.get("exploration_stage", "Greenfield"))

            # Contained Mn metal (Mt) = tonnage × (grade / 100)
            contained_mn_Mt = round(tonnage * grade / 100.0, 6)

            # Uncertainty-adjusted tonnage (conservative estimate)
            conf_factor  = STAGE_CONFIDENCE.get(stage, 0.3)
            adj_tonnage  = round(tonnage * conf_factor * (1 - uncertainty / 200), 6)
            adj_tonnage  = max(adj_tonnage, 0.0)

            category     = self._resource_category(uncertainty)

            # Indicative value (USD million) — demo only
            value_usd_m  = round(contained_mn_Mt * 1e6 * MN_PRICE_USD_PER_TONNE / 1e6, 3)

            economic_flag = (
                grade >= GRADE_ECONOMIC_HIGH and
                tonnage > 0.1 and
                uncertainty < 60.0
            )

            results.append({
                "location_id":         str(row.get("location_id", "")),
                "geological_zone":     str(row.get("geological_zone", "")),
                "exploration_stage":   stage,
                "manganese_grade_pct": round(grade, 4),
                "estimated_tonnage_Mt": round(tonnage, 4),
                "resource_uncertainty_pct": round(uncertainty, 4),
                "contained_mn_Mt":     contained_mn_Mt,
                "adjusted_tonnage_Mt": adj_tonnage,
                "resource_category":   category,
                "confidence_factor":   conf_factor,
                "indicative_value_usd_m": value_usd_m,
                "economic_potential":  economic_flag,
            })
        return results

    def _portfolio_summary(self, assessments: list) -> dict:
        if not assessments:
            return {}
        total_mn   = sum(a["contained_mn_Mt"] for a in assessments)
        total_ton  = sum(a["estimated_tonnage_Mt"] for a in assessments)
        adj_ton    = sum(a["adjusted_tonnage_Mt"] for a in assessments)
        avg_grade  = np.mean([a["manganese_grade_pct"] for a in assessments])
        total_val  = sum(a["indicative_value_usd_m"] for a in assessments)

        return {
            "total_locations":           len(assessments),
            "total_contained_mn_Mt":     round(total_mn, 4),
            "total_estimated_tonnage_Mt": round(total_ton, 4),
            "total_adjusted_tonnage_Mt": round(adj_ton, 4),
            "mean_manganese_grade_pct":  round(float(avg_grade), 4),
            "total_indicative_value_usd_m": round(total_val, 3),
            "economic_prospects_count":  sum(1 for a in assessments if a["economic_potential"]),
        }

    def _category_counts(self, assessments: list) -> dict:
        counts = {"Measured": 0, "Indicated": 0, "Inferred": 0}
        for a in assessments:
            counts[a["resource_category"]] = counts.get(a["resource_category"], 0) + 1
        return counts

    def _top_locations(self, assessments: list, n: int = 10) -> list:
        """Top n locations by contained Mn metal (Mt)."""
        sorted_a = sorted(assessments, key=lambda x: x["contained_mn_Mt"], reverse=True)
        return [
            {
                "rank":                i + 1,
                "location_id":        a["location_id"],
                "geological_zone":    a["geological_zone"],
                "manganese_grade_pct": a["manganese_grade_pct"],
                "contained_mn_Mt":    a["contained_mn_Mt"],
                "resource_category":  a["resource_category"],
                "economic_potential": a["economic_potential"],
            }
            for i, a in enumerate(sorted_a[:n])
        ]

    def _economic_prospects(self, assessments: list) -> list:
        return [a["location_id"] for a in assessments if a["economic_potential"]]
