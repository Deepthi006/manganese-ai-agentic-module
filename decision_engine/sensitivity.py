"""
decision_engine/sensitivity.py
===============================
Stage 5 — Weight sensitivity and ranking-robustness analysis.

Because the criterion weights are INITIAL EXPERIMENTAL values, the engine
reports how much the ranking changes when each weight is perturbed by ±p
(default 20 %) with the remaining weights re-normalised to sum to 1, and how
the ranking changes under each supply-shortage interpretation.

Rank agreement is measured with Spearman rank correlation (pandas, no SciPy
dependency) and top-10 overlap.
"""

from __future__ import annotations

import copy

import pandas as pd

from decision_engine.config import CRITERIA, SUPPLY_SHORTAGE_EFFECTS, DecisionConfig
from decision_engine.scoring import criteria_matrix, score_locations, totals_for_weights


def _ranking(totals: pd.Series) -> list:
    df = totals.rename("score").reset_index().rename(columns={"index": "location_id"})
    df = df.sort_values(["score", "location_id"], ascending=[False, True])
    return df["location_id"].tolist()


def spearman(a: pd.Series, b: pd.Series) -> float:
    a, b = a.align(b, join="inner")
    if len(a) < 2:
        return 1.0
    val = a.rank().corr(b.rank())
    return 1.0 if pd.isna(val) else round(float(val), 4)


def top_k_overlap(order_a: list, order_b: list, k: int = 10) -> int:
    return len(set(order_a[:k]) & set(order_b[:k]))


def perturbed_weights(base: dict, criterion: str, factor: float) -> dict:
    w = dict(base)
    w[criterion] = base[criterion] * factor
    total = sum(w.values())
    return {c: w[c] / total for c in CRITERIA}


def weight_sensitivity(targets: list[dict], config: DecisionConfig, k: int = 10) -> dict:
    matrix = criteria_matrix(targets)
    base_totals = totals_for_weights(matrix, config.criterion_weights)
    base_order = _ranking(base_totals)
    p = config.sensitivity_perturbation

    runs = []
    for c in CRITERIA:
        for direction, factor in (("+", 1 + p), ("-", 1 - p)):
            w = perturbed_weights(config.criterion_weights, c, factor)
            totals = totals_for_weights(matrix, w)
            order = _ranking(totals)
            runs.append({
                "criterion": c,
                "change": f"{direction}{int(round(p * 100))}%",
                "weights": {k2: round(v, 4) for k2, v in w.items()},
                "spearman_vs_baseline": spearman(base_totals, totals),
                f"top{k}_overlap": top_k_overlap(base_order, order, k),
                "new_top1": order[0],
            })

    min_rho = min(r["spearman_vs_baseline"] for r in runs)
    min_overlap = min(r[f"top{k}_overlap"] for r in runs)
    robustness = "HIGH" if min_overlap >= 8 and min_rho >= 0.95 else \
                 "MODERATE" if min_overlap >= 6 and min_rho >= 0.90 else "LOW"
    return {
        "perturbation": p,
        "baseline_top1": base_order[0],
        "runs": runs,
        "min_spearman": min_rho,
        f"min_top{k}_overlap": min_overlap,
        "robustness": robustness,
        "note": "Weights are experimental; this analysis shows ranking stability, not correctness.",
    }


def supply_effect_sensitivity(inputs, config: DecisionConfig, targets: list[dict], k: int = 10) -> dict:
    """Re-score under each supply-shortage interpretation and compare rankings."""
    base = pd.Series({t["location_id"]: t["strategic_priority_score"] for t in targets})
    base_order = [t["location_id"] for t in targets]
    out = {}
    for effect in SUPPLY_SHORTAGE_EFFECTS:
        if effect == config.supply_shortage_effect:
            continue
        cfg = copy.deepcopy(config)
        cfg.supply_shortage_effect = effect
        alt = score_locations(inputs, cfg)
        alt_scores = pd.Series({t["location_id"]: t["strategic_priority_score"] for t in alt})
        alt_order = [t["location_id"] for t in alt]
        out[effect] = {
            "spearman_vs_baseline": spearman(base, alt_scores),
            f"top{k}_overlap": top_k_overlap(base_order, alt_order, k),
            "top5": alt_order[:5],
        }
    return {"baseline_effect": config.supply_shortage_effect, "alternatives": out}


def compare_with_stage4(targets: list[dict], decision_stage4: dict, k: int = 10) -> dict:
    """Compare the Stage 5 ranking with the Stage 4 Exploration Decision Agent ranking."""
    ranked = decision_stage4.get("ranked_locations") or []
    if not ranked:
        return {"available": False, "reason": "Stage 4 Exploration Decision Agent outputs not available."}
    s4 = pd.Series({r["location_id"]: r["decision_score"] for r in ranked})
    s5 = pd.Series({t["location_id"]: t["strategic_priority_score"] for t in targets})
    s4_order = [r["location_id"] for r in sorted(ranked, key=lambda r: r["rank"])]
    s5_order = [t["location_id"] for t in targets]
    s4_tiers = {r["location_id"]: r["decision_tier"] for r in ranked}
    same_tier = sum(1 for t in targets if s4_tiers.get(t["location_id"]) == t["score_tier"])
    return {
        "available": True,
        "spearman_rank_correlation": spearman(s4, s5),
        f"top{k}_overlap": top_k_overlap(s4_order, s5_order, k),
        "stage4_top5": s4_order[:5],
        "stage5_top5": s5_order[:5],
        "same_tier_count": same_tier,
        "total": len(targets),
        "differences_explained": [
            "Stage 5 uses FIXED normalisation bounds; Stage 4 divides by the dataset maximum.",
            "Stage 5 adds zone geological score, host-rock potential and a separate resource-confidence criterion.",
            "Stage 5 separates supply shortage from operational/data risk (Stage 4 inverts the blended risk score).",
        ],
    }
