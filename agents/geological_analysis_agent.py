"""
agents/geological_analysis_agent.py
=====================================
Agent 2 — Geological Analysis Agent

Analyses geological features of the dataset to characterise exploration zones.

Responsibilities:
  - Compute per-zone statistics (mean Mn grade, magnetic intensity, prospectivity)
  - Classify rock types by manganese-bearing potential
  - Identify high-prospectivity clusters
  - Flag geologically anomalous records
  - Provide zone-level favourability rankings

All calculations are transparent, deterministic Python/NumPy — no LLM.
"""

import logging
from collections import defaultdict

import numpy as np
import pandas as pd

from agents.base_agent import BaseAgent, AgentError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Domain constants
# ---------------------------------------------------------------------------
# Rock types ranked by Mn-hosting potential (1=highest, 7=lowest)
ROCK_MN_POTENTIAL = {
    "Gondite":                      1,
    "Banded Iron Formation (BIF)":  2,
    "Ferruginous Quartzite":        3,
    "Phyllite with Mn-oxide":       4,
    "Laterite":                     5,
    "Metasediment":                 6,
    "Gneiss":                       7,
}

# Prospectivity thresholds
HIGH_PROSPECTIVITY  = 65.0
MED_PROSPECTIVITY   = 40.0

# Manganese grade thresholds (%)
HIGH_GRADE = 35.0
MED_GRADE  = 20.0

# Minimum records per zone for reliable statistics
MIN_ZONE_RECORDS = 5


class GeologicalAnalysisAgent(BaseAgent):
    """
    Performs geological characterisation of the exploration dataset.

    Outputs dict keys:
      zone_statistics     : dict — per-zone descriptive stats
      zone_ranking        : list — zones ranked by composite geological score
      rock_type_summary   : dict — per rock-type record counts and avg Mn grade
      high_prospectivity_zones : list — zones with mean prospectivity > threshold
      anomalous_records   : list — location_ids of geologically anomalous records
      grade_distribution  : dict — count of high/medium/low grade records
      overall_geological_summary : str
    """

    def __init__(self):
        super().__init__(name="Geological Analysis Agent", critical=False)

    # ------------------------------------------------------------------
    # REAL_BHARVELI mode (additive; the simulated _run() below is unchanged)
    # ------------------------------------------------------------------
    @staticmethod
    def _real_targets(inputs: dict) -> list:
        targets = inputs.get("real_targets") or []
        valid = inputs.get("validated_target_ids")
        if valid is not None:
            targets = [t for t in targets if t["target_id"] in set(valid)]
        if not targets:
            from agents.base_agent import AgentError
            raise AgentError("No validated real targets available for geological analysis.")
        return targets

    def _run_real(self, inputs: dict) -> dict:
        """
        Explain each real target from the team model evidence: prospectivity score, the two
        sub-scores, SHAP feature contributions (model output units — not probabilities or
        percentages) grouped by sensing modality, and the model uncertainty.
        """
        import statistics as stats
        targets = self._real_targets(inputs)
        n = len(targets)
        by_score = sorted(targets, key=lambda t: (-t["score"], t["target_id"]))
        score_rank = {t["target_id"]: i for i, t in enumerate(by_score, 1)}
        med_geo = stats.median(t["geologic_setting_score"] for t in targets if t.get("geologic_setting_score") is not None)
        med_sur = stats.median(t["surface_analogue_score"] for t in targets if t.get("surface_analogue_score") is not None)
        med_unc = stats.median(t["uncertainty"] for t in targets if t.get("uncertainty") is not None)

        feat, modality, analyses = {}, {}, []
        for t in by_score:
            drivers = t.get("shap_drivers") or []
            pos = sorted([d for d in drivers if d["shap"] > 0], key=lambda d: -d["shap"])
            neg = sorted([d for d in drivers if d["shap"] < 0], key=lambda d: d["shap"])
            mod_net = {}
            for d in drivers:
                mod_net[d["modality"]] = round(mod_net.get(d["modality"], 0) + d["shap"], 4)
                f = feat.setdefault(d["feature"], {"feature": d["feature"], "modality": d["modality"], "abs_sum": 0.0,
                                                   "n_targets": 0, "n_positive": 0, "n_negative": 0})
                f["abs_sum"] += abs(d["shap"]); f["n_targets"] += 1
                f["n_positive" if d["shap"] > 0 else "n_negative"] += 1
                modality[d["modality"]] = modality.get(d["modality"], 0.0) + abs(d["shap"])
            geo, sur, unc = t.get("geologic_setting_score"), t.get("surface_analogue_score"), t.get("uncertainty")
            reasons = []
            if pos and pos[0]["modality"] == "structure":
                reasons.append(f"strongest support is structural ({pos[0]['feature']}, SHAP {pos[0]['shap']:+.3f})")
            elif pos:
                reasons.append(f"strongest support is {pos[0]['modality']} ({pos[0]['feature']}, SHAP {pos[0]['shap']:+.3f})")
            if geo is not None and geo >= med_geo:
                reasons.append(f"geologic-setting score {geo:.3f} is at or above the portfolio median ({med_geo:.3f})")
            if sur is not None and sur >= med_sur:
                reasons.append(f"surface-analogue score {sur:.3f} is at or above the portfolio median ({med_sur:.3f})")
            if t.get("dist_to_known_working_m") is not None and t["dist_to_known_working_m"] <= 1000:
                reasons.append(f"lies {t['dist_to_known_working_m']:.0f} m from the known MOIL working (same mineralised setting likely)")
            cautions = []
            if unc is not None and unc > med_unc:
                cautions.append(f"model uncertainty {unc:.3f} is above the portfolio median ({med_unc:.3f})")
            if neg:
                cautions.append(f"largest negative contribution: {neg[0]['feature']} (SHAP {neg[0]['shap']:+.3f}, {neg[0]['modality']})")
            if t.get("area_ha") is not None and t["area_ha"] < 1:
                cautions.append(f"very small footprint ({t['area_ha']} ha ≈ {t['area_ha'] * 25:.0f} pixels of 20 m)")
            if geo is not None and sur is not None and abs(geo - sur) > 0.05:
                cautions.append(f"sub-scores disagree (setting {geo:.3f} vs analogue {sur:.3f})")
            expl = (f"{t['target_id']} is #{score_rank[t['target_id']]} of {n} by prospectivity score ({t['score']:.4f}, "
                    f"relative percentile). " + ("Supporting evidence: " + "; ".join(reasons) + ". " if reasons else "")
                    + ("Cautions: " + "; ".join(cautions) + ". " if cautions else "")
                    + "These are satellite-proxy indicators, not mineral identification or assays.")
            analyses.append({
                "target_id": t["target_id"], "score_rank": score_rank[t["target_id"]], "prospectivity_score": t["score"],
                "geologic_setting_score": geo, "surface_analogue_score": sur, "uncertainty": unc,
                "uncertainty_vs_median": None if unc is None else ("above" if unc > med_unc else "at_or_below"),
                "subscore_agreement_abs_diff": None if geo is None or sur is None else round(abs(geo - sur), 4),
                "top_positive_contributions": pos, "top_negative_contributions": neg,
                "modality_net_shap": mod_net,
                "structural_support": any(d["modality"] == "structure" for d in pos[:2]),
                "supporting_reasons": reasons, "cautions": cautions, "explanation": expl,
                "shap_available": bool(drivers),
            })
        total_mod = sum(modality.values()) or 1.0
        importance = sorted(({**f, "mean_abs_shap": round(f["abs_sum"] / f["n_targets"], 4),
                              "abs_sum": round(f["abs_sum"], 4)} for f in feat.values()),
                            key=lambda f: -f["abs_sum"])
        modality_share = {k: round(v / total_mod, 4) for k, v in sorted(modality.items(), key=lambda kv: -kv[1])}
        high = [t["target_id"] for t in by_score if t.get("priority") == "high"]
        dominant = next(iter(modality_share), "n/a")
        summary = (f"{n} real Bharveli targets analysed. Prospectivity scores span {by_score[-1]['score']:.4f}–"
                   f"{by_score[0]['score']:.4f} (narrow; all are high relative percentiles of the study area). "
                   f"Across the reported SHAP drivers the dominant evidence modality is '{dominant}' "
                   f"({modality_share.get(dominant, 0):.0%} of |SHAP|); the most frequent driver is "
                   f"{importance[0]['feature'] if importance else 'n/a'}. Geology vectors are unavailable, so "
                   "structure is inferred from DEM lineaments only.")
        return {
            "data_mode": "REAL_BHARVELI",
            "target_analyses": analyses,
            "feature_importance": importance,
            "modality_importance_share": modality_share,
            "high_prospectivity_targets": high,
            "portfolio_statistics": {"n_targets": n, "score_min": by_score[-1]["score"], "score_max": by_score[0]["score"],
                                     "median_geologic_setting": med_geo, "median_surface_analogue": med_sur,
                                     "median_uncertainty": med_unc},
            "overall_geological_summary": summary,
            "shap_note": ("SHAP values are additive contributions in the team model's output units. They are NOT "
                          "probabilities or percentages. Only each target's top 5 positive and top 3 negative drivers "
                          "are stored in the source, so importance is computed over reported drivers only."),
            "evidence_limitations": [
                "No GSI geology/fault vectors — structural evidence is DEM-derived lineament density (proxy).",
                "Spectral indices are broadband Sentinel-2 proxies, not mineral identification.",
                "Team model confidence is 'low (spatial validation weak)'.",
            ],
            "agent_status": "SUCCESS",
            "agent_warnings": ["Geology vectors unavailable; structural evidence is a DEM proxy."],
        }

    def _run(self, inputs: dict) -> dict:
        df = self._get_df(inputs)
        df = self._coerce_numerics(df)

        zone_stats     = self._compute_zone_statistics(df)
        zone_ranking   = self._rank_zones(zone_stats)
        rock_summary   = self._rock_type_summary(df)
        high_prosp     = self._high_prospectivity_zones(zone_stats)
        anomalies      = self._detect_anomalies(df)
        grade_dist     = self._grade_distribution(df)
        summary        = self._overall_summary(zone_ranking, grade_dist, high_prosp)

        return {
            "zone_statistics":           zone_stats,
            "zone_ranking":              zone_ranking,
            "rock_type_summary":         rock_summary,
            "high_prospectivity_zones":  high_prosp,
            "anomalous_records":         anomalies,
            "grade_distribution":        grade_dist,
            "overall_geological_summary": summary,
        }

    # ------------------------------------------------------------------
    # Private methods
    # ------------------------------------------------------------------
    def _get_df(self, inputs: dict) -> pd.DataFrame:
        if "dataframe" in inputs:
            return inputs["dataframe"].copy()
        if "dataset_path" in inputs:
            return pd.read_csv(inputs["dataset_path"])
        raise AgentError("No 'dataframe' or 'dataset_path' in inputs.")

    def _coerce_numerics(self, df: pd.DataFrame) -> pd.DataFrame:
        num_cols = [
            "manganese_grade_pct", "iron_content_pct", "magnetic_intensity_nT",
            "prospectivity_score", "estimated_tonnage_Mt", "resource_uncertainty_pct",
            "depth_to_ore_m",
        ]
        for col in num_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def _compute_zone_statistics(self, df: pd.DataFrame) -> dict:
        """Per-zone descriptive statistics."""
        stats = {}
        for zone, grp in df.groupby("geological_zone"):
            if len(grp) < MIN_ZONE_RECORDS:
                self.logger.warning("Zone '%s' has only %d records — stats may be unreliable.", zone, len(grp))
            stats[zone] = {
                "record_count":           int(len(grp)),
                "mean_mn_grade_pct":      round(grp["manganese_grade_pct"].mean(), 3),
                "std_mn_grade_pct":       round(grp["manganese_grade_pct"].std(), 3),
                "max_mn_grade_pct":       round(grp["manganese_grade_pct"].max(), 3),
                "mean_iron_pct":          round(grp["iron_content_pct"].mean(), 3),
                "mean_magnetic_nT":       round(grp["magnetic_intensity_nT"].mean(), 3),
                "mean_prospectivity":     round(grp["prospectivity_score"].mean(), 3),
                "max_prospectivity":      round(grp["prospectivity_score"].max(), 3),
                "mean_tonnage_Mt":        round(grp["estimated_tonnage_Mt"].mean(), 3),
                "mean_uncertainty_pct":   round(grp["resource_uncertainty_pct"].mean(), 3),
                "high_grade_count":       int((grp["manganese_grade_pct"] >= HIGH_GRADE).sum()),
                "pct_high_grade":         round(
                    (grp["manganese_grade_pct"] >= HIGH_GRADE).mean() * 100, 2
                ),
            }
        return stats

    def _rank_zones(self, zone_stats: dict) -> list:
        """
        Rank zones by a composite geological score:
          40% mean Mn grade (normalised 0–60)
          30% mean prospectivity (normalised 0–100)
          20% % high-grade records
          10% mean magnetic intensity (normalised 0–700)
        """
        rows = []
        for zone, s in zone_stats.items():
            mn_norm    = s["mean_mn_grade_pct"]  / 60.0
            prosp_norm = s["mean_prospectivity"]  / 100.0
            hg_norm    = s["pct_high_grade"]      / 100.0
            mag_norm   = s["mean_magnetic_nT"]    / 700.0
            score = (0.40 * mn_norm + 0.30 * prosp_norm +
                     0.20 * hg_norm + 0.10 * mag_norm) * 100.0
            rows.append({
                "zone":              zone,
                "geological_score":  round(score, 3),
                "rank":              None,
                "mean_mn_grade_pct": s["mean_mn_grade_pct"],
                "mean_prospectivity": s["mean_prospectivity"],
                "pct_high_grade":    s["pct_high_grade"],
                "record_count":      s["record_count"],
            })

        rows.sort(key=lambda r: r["geological_score"], reverse=True)
        for i, r in enumerate(rows):
            r["rank"] = i + 1
        return rows

    def _rock_type_summary(self, df: pd.DataFrame) -> dict:
        """Per rock-type counts and average Mn grade."""
        summary = {}
        for rock, grp in df.groupby("rock_type"):
            summary[rock] = {
                "count":             int(len(grp)),
                "mean_mn_grade_pct": round(grp["manganese_grade_pct"].mean(), 3),
                "mn_potential_rank": ROCK_MN_POTENTIAL.get(rock, 99),
            }
        return summary

    def _high_prospectivity_zones(self, zone_stats: dict) -> list:
        """Return zones whose mean prospectivity exceeds the high threshold."""
        return [
            zone for zone, s in zone_stats.items()
            if s["mean_prospectivity"] >= HIGH_PROSPECTIVITY
        ]

    def _detect_anomalies(self, df: pd.DataFrame) -> list:
        """
        Flag anomalous records:
        - Mn grade > 60 % (unrealistically high)
        - Iron > 50 % with Mn > 40 % simultaneously (geochemically unusual)
        - Prospectivity > 95 (statistically extreme)
        """
        anomalies = []
        if "manganese_grade_pct" in df.columns:
            mask = df["manganese_grade_pct"] > 60.0
            anomalies.extend(df.loc[mask, "location_id"].tolist())

        if {"iron_content_pct", "manganese_grade_pct"}.issubset(df.columns):
            mask = (df["iron_content_pct"] > 50) & (df["manganese_grade_pct"] > 40)
            anomalies.extend(df.loc[mask, "location_id"].tolist())

        if "prospectivity_score" in df.columns:
            mask = df["prospectivity_score"] > 95.0
            anomalies.extend(df.loc[mask, "location_id"].tolist())

        return list(set(anomalies))

    def _grade_distribution(self, df: pd.DataFrame) -> dict:
        """Classify records into High / Medium / Low grade bands."""
        if "manganese_grade_pct" not in df.columns:
            return {}
        grades = pd.to_numeric(df["manganese_grade_pct"], errors="coerce")
        return {
            "high_grade_count":   int((grades >= HIGH_GRADE).sum()),
            "medium_grade_count": int(((grades >= MED_GRADE) & (grades < HIGH_GRADE)).sum()),
            "low_grade_count":    int((grades < MED_GRADE).sum()),
            "high_grade_pct":     round((grades >= HIGH_GRADE).mean() * 100, 2),
            "mean_grade_pct":     round(grades.mean(), 3),
            "max_grade_pct":      round(grades.max(), 3),
        }

    def _overall_summary(self, zone_ranking: list, grade_dist: dict, high_prosp: list) -> str:
        if not zone_ranking:
            return "Insufficient data for geological summary."
        top = zone_ranking[0]
        hg_pct = grade_dist.get("high_grade_pct", 0)
        return (
            f"Top geological zone: {top['zone']} "
            f"(composite score {top['geological_score']:.1f}/100, "
            f"mean Mn {top['mean_mn_grade_pct']:.1f}%). "
            f"{len(high_prosp)} zone(s) with high mean prospectivity. "
            f"{hg_pct:.1f}% of records classified as high-grade (>={HIGH_GRADE}% Mn). "
            "NOTE: Based on simulated data — requires real field validation."
        )
