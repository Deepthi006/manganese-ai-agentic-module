"""
agents/production_risk_agent.py
================================
Agent 4 — Production Risk Assessment Agent

Analyses the gap between predicted production and expected demand to
identify supply risk locations and project-level production shortfall.

Risk scoring is fully transparent, rule-based Python arithmetic.
No LLM is involved in any risk calculation.

DISCLAIMER: All production and demand figures are simulated.
They must not be used for real supply-chain or investment decisions.
"""

import logging

import numpy as np
import pandas as pd

from agents.base_agent import BaseAgent, AgentError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Risk thresholds
# ---------------------------------------------------------------------------
# Supply gap = expected_demand - predicted_production (kt/yr)
CRITICAL_GAP_KT_YR = 500.0   # Gap > 500 kt/yr → CRITICAL
HIGH_GAP_KT_YR     = 200.0   # Gap > 200 kt/yr → HIGH
MEDIUM_GAP_KT_YR   = 50.0    # Gap > 50  kt/yr → MEDIUM
# Otherwise: LOW

RISK_WEIGHTS = {
    "gap_score":             0.40,  # production vs demand gap magnitude
    "uncertainty_score":     0.30,  # resource uncertainty
    "exploration_stage_score": 0.30, # maturity of project
}

# Earlier-stage projects carry higher production risk
STAGE_RISK = {
    "Greenfield":        1.0,
    "Prospect":          0.80,
    "Scout Drilling":    0.60,
    "Advanced Drilling": 0.35,
    "Pre-feasibility":   0.15,
}


class ProductionRiskAgent(BaseAgent):
    """
    Scores production and supply risk for each location.

    Outputs dict keys:
      location_risks      : list[dict]  — per-location risk details
      risk_summary        : dict        — portfolio-level risk aggregation
      critical_risk_locs  : list[str]   — location_ids with CRITICAL risk
      high_risk_locs      : list[str]   — location_ids with HIGH risk
      total_supply_gap_kt_yr : float    — aggregate production shortfall
      risk_level_counts   : dict        — counts per risk level
      supply_risk_flag_analysis : dict  — validation of supply_risk_flag column
    """

    def __init__(self):
        super().__init__(name="Production Risk Assessment Agent", critical=False)

    # ------------------------------------------------------------------
    # REAL_BHARVELI mode (additive; the simulated _run() below is unchanged)
    # ------------------------------------------------------------------
    _ACTUAL_STATUSES = ("final", "revised", "provisional", "govt_provisional")

    def _run_real(self, inputs: dict) -> dict:
        """
        Target-level production risk is NOT APPLICABLE (undeveloped targets, no production).
        The simulated production dataset is NOT used in this mode. Instead the agent derives a
        national / company supply context from OFFICIAL statistics (IBM yearbooks, MOIL releases)
        in reference/production_panel.csv, labelled as such.
        """
        from agents.geological_analysis_agent import GeologicalAnalysisAgent
        targets = GeologicalAnalysisAgent._real_targets(inputs)
        panel = (inputs.get("real_context") or {}).get("production_panel") or []

        def series(entity, metric, actual_only=True):
            rows = [r for r in panel if r.get("entity") == entity and r.get("metric") == metric
                    and (not actual_only or r.get("status") in self._ACTUAL_STATUSES)]
            return {r["fiscal_year"]: {"value_t": r["value_tonnes"], "status": r["status"], "source": r["source"]}
                    for r in sorted(rows, key=lambda r: r["fiscal_year"])}

        prod, imp, exp = (series("All_India", m) for m in ("production_ore", "imports_ore", "exports_ore"))
        moil = series("MOIL_Limited", "production_ore")
        moil_targets = series("MOIL_Limited", "production_ore_target", actual_only=False)
        balaghat = series("MOIL_Balaghat_Mine", "production_rom")
        dependence = {}
        for fy in sorted(set(prod) & set(imp) & set(exp)):
            supply = prod[fy]["value_t"] + imp[fy]["value_t"] - exp[fy]["value_t"]
            dependence[fy] = round(imp[fy]["value_t"] / supply, 4) if supply > 0 else None
        cagr = None
        if len(moil) >= 2:
            ys = sorted(moil)
            n_years = int(ys[-1][:4]) - int(ys[0][:4])
            if n_years > 0:
                cagr = round((moil[ys[-1]]["value_t"] / moil[ys[0]]["value_t"]) ** (1 / n_years) - 1, 4)
        latest_dep = dependence[max(dependence)] if dependence else None
        level = (None if latest_dep is None else "HIGH" if latest_dep >= 0.5 else "MEDIUM" if latest_dep >= 0.25 else "LOW")
        warnings = ["Target-level production risk is NOT APPLICABLE (no production at undeveloped targets).",
                    "Simulated production/demand data are not used in REAL_BHARVELI mode."]
        if not panel:
            warnings.append("Official production panel not found — national supply context unavailable.")
        return {
            "data_mode": "REAL_BHARVELI",
            "target_level_risk": [{"target_id": t["target_id"], "risk_level": "NOT_APPLICABLE",
                                   "reason": "Undeveloped exploration target — no production or demand exists."}
                                  for t in targets],
            "risk_level_counts": {"NOT_APPLICABLE": len(targets)},
            "critical_risk_locs": [], "high_risk_locs": [],
            "simulated_data_used": False,
            "national_supply_context": {
                "label": "OFFICIAL STATISTICS (real, national/company level) — not target-level, not a forecast",
                "india_production_t": prod, "india_imports_t": imp, "india_exports_t": exp,
                "import_dependence_ratio": dependence,
                "import_dependence_definition": "imports / (production + imports − exports), same fiscal year",
                "latest_import_dependence": latest_dep,
                "supply_dependence_level": level,
                "supply_dependence_thresholds": "HIGH ≥ 0.50, MEDIUM ≥ 0.25, otherwise LOW",
                "moil_production_t": moil, "moil_production_cagr": cagr,
                "moil_targets_t": {k: {**v, "note": "management target — plan, not actual"} for k, v in moil_targets.items()},
                "balaghat_mine_rom_t": balaghat,
            } if panel else None,
            "interpretation": (None if latest_dep is None else
                               f"In FY {max(dependence)} imports supplied {latest_dep:.0%} of India's apparent manganese-ore "
                               "supply (official data). This motivates domestic exploration but says nothing about any "
                               "individual target's future production."),
            "agent_status": "PARTIAL",
            "agent_warnings": warnings,
        }

    def _run(self, inputs: dict) -> dict:
        df = self._get_df(inputs)
        df = self._coerce_numerics(df)

        loc_risks   = self._assess_location_risks(df)
        summary     = self._portfolio_risk_summary(loc_risks)
        critical    = [r["location_id"] for r in loc_risks if r["risk_level"] == "CRITICAL"]
        high        = [r["location_id"] for r in loc_risks if r["risk_level"] == "HIGH"]
        level_counts= self._level_counts(loc_risks)
        flag_analysis = self._analyse_supply_flag(df)

        self.logger.info(
            "Risk assessment: CRITICAL=%d HIGH=%d MEDIUM=%d LOW=%d | "
            "Total gap=%.1f kt/yr",
            len(critical), len(high),
            level_counts.get("MEDIUM", 0), level_counts.get("LOW", 0),
            summary.get("total_supply_gap_kt_yr", 0),
        )

        return {
            "location_risks":          loc_risks,
            "risk_summary":            summary,
            "critical_risk_locs":      critical,
            "high_risk_locs":          high,
            "total_supply_gap_kt_yr":  summary.get("total_supply_gap_kt_yr", 0.0),
            "risk_level_counts":       level_counts,
            "supply_risk_flag_analysis": flag_analysis,
        }

    # ------------------------------------------------------------------
    def _get_df(self, inputs: dict) -> pd.DataFrame:
        if "dataframe" in inputs:
            return inputs["dataframe"].copy()
        if "dataset_path" in inputs:
            return pd.read_csv(inputs["dataset_path"])
        raise AgentError("No 'dataframe' or 'dataset_path' in inputs.")

    def _coerce_numerics(self, df: pd.DataFrame) -> pd.DataFrame:
        for col in ["predicted_production_kt_yr", "expected_demand_kt_yr",
                    "resource_uncertainty_pct"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def _gap_risk_level(self, gap: float) -> str:
        if gap > CRITICAL_GAP_KT_YR:  return "CRITICAL"
        if gap > HIGH_GAP_KT_YR:      return "HIGH"
        if gap > MEDIUM_GAP_KT_YR:    return "MEDIUM"
        return "LOW"

    def _composite_risk_score(
        self, gap: float, uncertainty: float, stage: str,
        max_demand: float,
    ) -> float:
        """
        Compute a 0–100 composite risk score.
        Higher = more risk.
        """
        # Gap score: normalised to max demand (capped at 1)
        gap_score = min(max(gap, 0) / max(max_demand, 1), 1.0)

        # Uncertainty score: normalised 0–100
        unc_score = uncertainty / 100.0

        # Stage risk score
        stage_score = STAGE_RISK.get(stage, 0.6)

        composite = (
            RISK_WEIGHTS["gap_score"]              * gap_score +
            RISK_WEIGHTS["uncertainty_score"]      * unc_score +
            RISK_WEIGHTS["exploration_stage_score"] * stage_score
        ) * 100.0
        return round(composite, 3)

    def _assess_location_risks(self, df: pd.DataFrame) -> list:
        max_demand = df["expected_demand_kt_yr"].max() if "expected_demand_kt_yr" in df.columns else 1000.0

        results = []
        for _, row in df.iterrows():
            prod     = float(row.get("predicted_production_kt_yr", 0) or 0)
            demand   = float(row.get("expected_demand_kt_yr", 0) or 0)
            unc      = float(row.get("resource_uncertainty_pct", 50) or 50)
            stage    = str(row.get("exploration_stage", "Greenfield"))

            gap          = max(demand - prod, 0.0)
            surplus      = max(prod - demand, 0.0)
            risk_level   = self._gap_risk_level(gap)
            risk_score   = self._composite_risk_score(gap, unc, stage, max_demand)
            coverage_pct = round(prod / max(demand, 0.001) * 100, 2)

            results.append({
                "location_id":              str(row.get("location_id", "")),
                "geological_zone":          str(row.get("geological_zone", "")),
                "exploration_stage":        stage,
                "predicted_production_kt_yr": round(prod, 4),
                "expected_demand_kt_yr":    round(demand, 4),
                "supply_gap_kt_yr":         round(gap, 4),
                "supply_surplus_kt_yr":     round(surplus, 4),
                "production_coverage_pct":  coverage_pct,
                "resource_uncertainty_pct": round(unc, 4),
                "risk_level":               risk_level,
                "risk_score":               risk_score,
                "supply_risk_flag":         int(row.get("supply_risk_flag", 0)),
            })
        return results

    def _portfolio_risk_summary(self, loc_risks: list) -> dict:
        if not loc_risks:
            return {}
        gaps    = [r["supply_gap_kt_yr"]    for r in loc_risks]
        scores  = [r["risk_score"]          for r in loc_risks]
        prods   = [r["predicted_production_kt_yr"] for r in loc_risks]
        demands = [r["expected_demand_kt_yr"]       for r in loc_risks]

        return {
            "total_locations":           len(loc_risks),
            "total_supply_gap_kt_yr":    round(sum(gaps), 3),
            "mean_supply_gap_kt_yr":     round(np.mean(gaps), 3),
            "max_supply_gap_kt_yr":      round(max(gaps), 3),
            "mean_risk_score":           round(np.mean(scores), 3),
            "max_risk_score":            round(max(scores), 3),
            "total_production_kt_yr":    round(sum(prods), 3),
            "total_demand_kt_yr":        round(sum(demands), 3),
            "portfolio_coverage_pct":    round(sum(prods) / max(sum(demands), 0.001) * 100, 2),
        }

    def _level_counts(self, loc_risks: list) -> dict:
        counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for r in loc_risks:
            counts[r["risk_level"]] = counts.get(r["risk_level"], 0) + 1
        return counts

    def _analyse_supply_flag(self, df: pd.DataFrame) -> dict:
        """Verify supply_risk_flag consistency with production vs demand."""
        if not {"supply_risk_flag", "predicted_production_kt_yr",
                "expected_demand_kt_yr"}.issubset(df.columns):
            return {"available": False}

        expected = (df["expected_demand_kt_yr"] > df["predicted_production_kt_yr"]).astype(int)
        actual   = pd.to_numeric(df["supply_risk_flag"], errors="coerce").fillna(0).astype(int)
        agree    = (expected == actual).sum()
        total    = len(df)
        return {
            "available":        True,
            "total_records":    total,
            "consistent_rows":  int(agree),
            "inconsistent_rows": int(total - agree),
            "flag_pct_at_risk":  round(actual.mean() * 100, 2),
        }
