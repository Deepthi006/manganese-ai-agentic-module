"""
decision_engine/real_mode.py
=============================
Transparent ranking of REAL Bharveli targets on SUPPORTED evidence only.

Criteria (each in [0, 1], higher = more supporting evidence)
-------------------------------------------------------------
  prospectivity         team model score (relative percentile, uncalibrated)
  geologic_setting      team geologic-setting sub-score
  surface_analogue      team surface-analogue sub-score
  certainty             1 - model uncertainty
  brownfield_proximity  1 - min(distance to known working, 5000 m) / 5000 m
                        (5 km = the study-area buffer around the MOIL working)
  evidence_completeness share of the 7 supported fields + SHAP drivers present

  composite = sum(weight_c * criterion_c)        (weights sum to 1; see SCENARIOS)

A missing criterion is NOT imputed: its weight is removed and the remaining weights are
re-normalised, and the target is flagged (missing evidence lowers evidence_completeness).

Uncertainty: Monte-Carlo re-ranking (seeded) with prospectivity ~ Normal(score, uncertainty),
clipped to [0, 1]. Reported as rank intervals and "top-k frequency under the stated model
uncertainty" — this is rank stability, NOT a probability that manganese is present.

Never used (not available in real data): grade, tonnage, resource category, depth, magnetics,
production. Every target: review_status PENDING_HUMAN_REVIEW, drilling_authorised False,
reserve_status NOT_A_RESERVE.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

import numpy as np

REAL_DE_VERSION = "1.0.0"
MC_SEED = 20261130
MC_DRAWS = 2000
PROXIMITY_SCALE_M = 5000.0
TOP_K = 5

SCENARIOS = {
    "baseline": {"prospectivity": 0.35, "geologic_setting": 0.20, "surface_analogue": 0.20,
                 "certainty": 0.10, "brownfield_proximity": 0.10, "evidence_completeness": 0.05},
    "geology_focus": {"prospectivity": 0.25, "geologic_setting": 0.35, "surface_analogue": 0.15,
                      "certainty": 0.10, "brownfield_proximity": 0.10, "evidence_completeness": 0.05},
    "certainty_focus": {"prospectivity": 0.30, "geologic_setting": 0.15, "surface_analogue": 0.15,
                        "certainty": 0.25, "brownfield_proximity": 0.10, "evidence_completeness": 0.05},
}
CRITERIA_EXPLAINED = {
    "prospectivity": "Team model prospectivity score (relative percentile within the study area; uncalibrated).",
    "geologic_setting": "Team geologic-setting sub-score (structural / terrain setting similarity).",
    "surface_analogue": "Team surface-analogue sub-score (spectral / SAR similarity to known workings).",
    "certainty": "1 − model uncertainty (higher = the team model is more certain).",
    "brownfield_proximity": "Closeness to the mapped MOIL working (1 at the working, 0 at ≥ 5 km).",
    "evidence_completeness": "Share of supported evidence fields present for the target (incl. SHAP drivers).",
}
EVIDENCE_FIELDS = ("score", "uncertainty", "area_ha", "dist_to_known_working_m",
                   "surface_analogue_score", "geologic_setting_score", "centroid_lon")
NOT_USED = ("manganese_grade_pct", "estimated_tonnage_Mt", "resource_category", "depth_to_ore_m",
            "magnetic_intensity_nT", "production / demand")
TIER_RULES = {
    "TIER_1_FOLLOW_UP": "median Monte-Carlo rank ≤ 5",
    "TIER_2_FOLLOW_UP": "median Monte-Carlo rank 6–10",
    "TIER_3_LOW_RELATIVE_EVIDENCE": "median Monte-Carlo rank > 10",
}
SAFETY = ("Decision support only. Every target requires human geological review. Prospectivity is not a "
          "probability of manganese, targets are not reserves, and no drilling is authorised by this system.")


def _ok(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def criteria(t: dict) -> dict:
    """Criterion values for one target; None where the evidence is missing."""
    d = t.get("dist_to_known_working_m")
    present = sum(_ok(t.get(f)) for f in EVIDENCE_FIELDS) + (1 if t.get("shap_drivers") else 0)
    return {
        "prospectivity": t["score"] if _ok(t.get("score")) else None,
        "geologic_setting": t["geologic_setting_score"] if _ok(t.get("geologic_setting_score")) else None,
        "surface_analogue": t["surface_analogue_score"] if _ok(t.get("surface_analogue_score")) else None,
        "certainty": max(0.0, 1 - t["uncertainty"]) if _ok(t.get("uncertainty")) else None,
        "brownfield_proximity": max(0.0, 1 - min(d, PROXIMITY_SCALE_M) / PROXIMITY_SCALE_M) if _ok(d) else None,
        "evidence_completeness": present / (len(EVIDENCE_FIELDS) + 1),
    }


def composite(crit: dict, weights: dict) -> tuple[float, dict, list]:
    """Weighted score with re-normalisation over available criteria. Returns (score, contributions, missing)."""
    avail = {k: w for k, w in weights.items() if crit.get(k) is not None}
    missing = [k for k in weights if crit.get(k) is None]
    total_w = sum(avail.values())
    if total_w <= 0:
        return 0.0, {}, missing
    contrib = {k: round(w / total_w * crit[k], 6) for k, w in avail.items()}
    return round(sum(contrib.values()), 6), contrib, missing


def rank_targets(targets: list, weights: Optional[dict] = None) -> list:
    """Deterministic ranking by composite (ties broken by target_id)."""
    weights = weights or SCENARIOS["baseline"]
    rows = []
    for t in targets:
        crit = criteria(t)
        score, contrib, missing = composite(crit, weights)
        rows.append({"target_id": t["target_id"], "composite_score": score, "criteria": crit,
                     "contributions": contrib, "missing_criteria": missing,
                     "prospectivity": t.get("score"), "uncertainty": t.get("uncertainty")})
    rows.sort(key=lambda r: (-r["composite_score"], r["target_id"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


def monte_carlo_ranks(targets: list, weights: dict, draws: int = MC_DRAWS, seed: int = MC_SEED) -> dict:
    """Rank distribution when the prospectivity score varies within the model's stated uncertainty."""
    rng = np.random.default_rng(seed)
    ids = [t["target_id"] for t in targets]
    crits = [criteria(t) for t in targets]
    base = np.array([composite(c, weights)[0] for c in crits])
    w_eff = []
    for c in crits:
        avail = {k: w for k, w in weights.items() if c.get(k) is not None}
        tw = sum(avail.values()) or 1.0
        w_eff.append(avail.get("prospectivity", 0.0) / tw)
    w_eff = np.array(w_eff)
    mu = np.array([t["score"] for t in targets], dtype=float)
    sd = np.array([t["uncertainty"] if _ok(t.get("uncertainty")) else 0.0 for t in targets], dtype=float)
    samples = np.clip(rng.normal(mu, sd, size=(draws, len(ids))), 0, 1)
    scores = base + w_eff * (samples - mu)
    order = np.argsort(-scores, axis=1, kind="stable")
    ranks = np.empty_like(order)
    rows = np.arange(draws)[:, None]
    ranks[rows, order] = np.arange(1, len(ids) + 1)
    out = {}
    for j, tid in enumerate(ids):
        r = ranks[:, j]
        out[tid] = {"median_rank": float(np.median(r)), "rank_p05": int(np.percentile(r, 5)),
                    "rank_p95": int(np.percentile(r, 95)), "top1_frequency": round(float((r == 1).mean()), 4),
                    f"top{TOP_K}_frequency": round(float((r <= TOP_K).mean()), 4)}
    return {"draws": draws, "seed": seed, "per_target": out}


def _spearman(a: list, b: list) -> float:
    n = len(a)
    if n < 2:
        return 1.0
    pos_b = {t: i for i, t in enumerate(b)}
    d2 = sum((i - pos_b[t]) ** 2 for i, t in enumerate(a))
    return round(1 - 6 * d2 / (n * (n * n - 1)), 4)


def weight_sensitivity(targets: list, weights: dict, factor: float = 0.2) -> list:
    base_order = [r["target_id"] for r in rank_targets(targets, weights)]
    out = []
    for crit in weights:
        for sign in (+1, -1):
            w = dict(weights)
            w[crit] = max(0.0, w[crit] * (1 + sign * factor))
            s = sum(w.values())
            w = {k: v / s for k, v in w.items()}
            order = [r["target_id"] for r in rank_targets(targets, w)]
            out.append({"criterion": crit, "change": f"{'+' if sign > 0 else '-'}{int(factor * 100)}%",
                        "spearman_vs_baseline": _spearman(base_order, order),
                        f"top{TOP_K}_overlap": len(set(base_order[:TOP_K]) & set(order[:TOP_K])),
                        "new_top1": order[0]})
    return out


def _tier(median_rank: float) -> str:
    return ("TIER_1_FOLLOW_UP" if median_rank <= 5 else
            "TIER_2_FOLLOW_UP" if median_rank <= 10 else "TIER_3_LOW_RELATIVE_EVIDENCE")


class RealDecisionError(Exception):
    pass


class RealDecisionEngine:
    """Stage 5 for REAL_BHARVELI: consumes the real orchestration result (no simulated inputs)."""

    def __init__(self, pipeline_result: dict, scenario: str = "baseline"):
        if scenario not in SCENARIOS:
            raise RealDecisionError(f"Unknown scenario {scenario!r}; choose from {list(SCENARIOS)}.")
        if (pipeline_result or {}).get("data_mode") != "REAL_BHARVELI":
            raise RealDecisionError("RealDecisionEngine requires a REAL_BHARVELI orchestration result.")
        self.pr, self.scenario, self.weights = pipeline_result, scenario, SCENARIOS[scenario]

    def _outputs(self, step: str) -> dict:
        s = (self.pr.get("pipeline_steps") or {}).get(step) or {}
        return s.get("outputs") or {} if s.get("status") in ("SUCCESS", "PARTIAL") else {}

    def run(self) -> dict:
        val, geo = self._outputs("step1_validation"), self._outputs("step2_geological")
        dec, rec = self._outputs("step3_decision"), self._outputs("step4_recommendation")
        targets = val.get("validated_targets") or []
        if not targets:
            raise RealDecisionError("No validated targets in the orchestration result (validation step missing or failed).")
        ranked = rank_targets(targets, self.weights)
        mc = monte_carlo_ranks(targets, self.weights)
        geo_by = {g["target_id"]: g for g in geo.get("target_analyses", [])}
        rec_by = {r["target_id"]: r for r in rec.get("target_recommendations", [])}
        agent5_order = [r["target_id"] for r in dec.get("ranked_targets", [])]
        by_id = {t["target_id"]: t for t in targets}
        out_targets = []
        for r in ranked:
            m = mc["per_target"][r["target_id"]]
            t = by_id[r["target_id"]]
            out_targets.append({
                **r,
                "rank_stability": m,
                "rank_uncertain": (m["rank_p95"] - m["rank_p05"]) >= 5,
                "decision_tier": _tier(m["median_rank"]),
                "area_ha": t.get("area_ha"), "dist_to_known_working_m": t.get("dist_to_known_working_m"),
                "centroid": [t.get("centroid_lon"), t.get("centroid_lat")],
                "geological_explanation": (geo_by.get(r["target_id"]) or {}).get("explanation"),
                "recommended_action": (rec_by.get(r["target_id"]) or {}).get("action"),
                "missing_evidence": list(NOT_USED) + r["missing_criteria"],
                "review_status": "PENDING_HUMAN_REVIEW",
                "review_required": True,
                "drilling_authorised": False,
                "reserve_status": "NOT_A_RESERVE — prospectivity hypothesis only",
            })
        tiers = {}
        for t in out_targets:
            tiers[t["decision_tier"]] = tiers.get(t["decision_tier"], 0) + 1
        order = [t["target_id"] for t in out_targets]
        return {
            "report_type": "REAL_BHARVELI_DECISION_REPORT",
            "data_mode": "REAL_BHARVELI",
            "engine_version": REAL_DE_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "stage4_run_id": self.pr.get("run_id"),
            "scenario": self.scenario,
            "weights": self.weights,
            "criteria_explained": CRITERIA_EXPLAINED,
            "tier_rules": TIER_RULES,
            "evidence_not_used": list(NOT_USED),
            "provenance": self.pr.get("provenance", {}),
            "ranked_targets": out_targets,
            "summary": {"n_targets": len(out_targets), "tier_counts": tiers, "top_target": order[0],
                        "agreement_with_agent5": {"spearman": _spearman(agent5_order, order) if len(agent5_order) == len(order) else None,
                                                  "same_top1": bool(agent5_order) and agent5_order[0] == order[0]}},
            "uncertainty": {"method": f"Monte-Carlo re-ranking, prospectivity ~ Normal(score, uncertainty), {mc['draws']} draws, seed {mc['seed']}",
                            "interpretation": "Rank stability under the team model's stated uncertainty — not a probability of manganese."},
            "sensitivity": weight_sensitivity(targets, self.weights),
            "human_review": {"required_for_all": True, "pending": len(out_targets), "drilling_authorised": False},
            "safety_statement": SAFETY,
        }
