"""
decision_engine/uncertainty.py
===============================
Stage 5 — Resource uncertainty assessment.

Uses the dataset's resource_uncertainty_pct together with the Resource
Assessment Agent's contained_mn_Mt, resource_category and confidence_factor.

Range model (simple symmetric band, experimental):
    low  = base × (1 − uncertainty/100)
    high = base × (1 + uncertainty/100)
applied to both estimated tonnage and contained Mn.

DISCLAIMER: Resource categories are simulated, JORC-inspired labels from the
Resource Assessment Agent. They are NOT JORC-compliant estimates.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

CATEGORY_ORDER = ("Measured", "Indicated", "Inferred")


def _band(base: float, unc_pct: float) -> dict:
    f = min(max(unc_pct, 0.0), 100.0) / 100.0
    return {"low": round(base * (1 - f), 6), "base": round(base, 6), "high": round(base * (1 + f), 6)}


def _uncertainty_class(unc_pct: float) -> str:
    if unc_pct < 20:
        return "LOW"
    if unc_pct < 45:
        return "MODERATE"
    if unc_pct < 60:
        return "HIGH"
    return "VERY_HIGH"


def location_uncertainty(target: dict) -> dict:
    ev = target["evidence"]
    unc = float(ev["resource_uncertainty_pct"])
    return {
        "location_id":              target["location_id"],
        "resource_category":        ev["resource_category"],
        "resource_uncertainty_pct": round(unc, 3),
        "uncertainty_class":        _uncertainty_class(unc),
        "stage_confidence_factor":  ev["confidence_factor"],
        "tonnage_Mt_range":         _band(float(ev["estimated_tonnage_Mt"]), unc),
        "contained_mn_Mt_range":    _band(float(ev["contained_mn_Mt"]), unc),
        "adjusted_tonnage_Mt":      ev["adjusted_tonnage_Mt"],
    }


def assess_uncertainty(targets: list[dict], resource_outputs: dict) -> dict:
    """Portfolio- and location-level resource uncertainty assessment."""
    per_loc = [location_uncertainty(t) for t in targets]

    by_cat = defaultdict(lambda: {"count": 0, "contained_mn_Mt": 0.0,
                                  "contained_mn_low_Mt": 0.0, "contained_mn_high_Mt": 0.0,
                                  "uncertainties": []})
    for u in per_loc:
        c = by_cat[u["resource_category"]]
        c["count"] += 1
        c["contained_mn_Mt"] += u["contained_mn_Mt_range"]["base"]
        c["contained_mn_low_Mt"] += u["contained_mn_Mt_range"]["low"]
        c["contained_mn_high_Mt"] += u["contained_mn_Mt_range"]["high"]
        c["uncertainties"].append(u["resource_uncertainty_pct"])

    total_cmn = sum(c["contained_mn_Mt"] for c in by_cat.values())
    categories = {}
    for cat in CATEGORY_ORDER + tuple(k for k in by_cat if k not in CATEGORY_ORDER):
        if cat not in by_cat:
            continue
        c = by_cat[cat]
        categories[cat] = {
            "count":                 c["count"],
            "contained_mn_Mt":       round(c["contained_mn_Mt"], 4),
            "contained_mn_low_Mt":   round(c["contained_mn_low_Mt"], 4),
            "contained_mn_high_Mt":  round(c["contained_mn_high_Mt"], 4),
            "share_of_contained_mn_pct": round(c["contained_mn_Mt"] / total_cmn * 100, 2) if total_cmn else 0.0,
            "mean_uncertainty_pct":  round(float(np.mean(c["uncertainties"])), 3),
        }

    class_counts = defaultdict(int)
    for u in per_loc:
        class_counts[u["uncertainty_class"]] += 1

    top_ids = {t["location_id"] for t in targets[:10]}
    top_unc = [u for u in per_loc if u["location_id"] in top_ids]

    agent_total = resource_outputs.get("total_contained_mn_Mt")
    return {
        "method": "Symmetric band: base × (1 ± uncertainty/100) — experimental, not geostatistical.",
        "portfolio": {
            "total_contained_mn_Mt":      round(total_cmn, 4),
            "total_contained_mn_low_Mt":  round(sum(c["contained_mn_low_Mt"] for c in by_cat.values()), 4),
            "total_contained_mn_high_Mt": round(sum(c["contained_mn_high_Mt"] for c in by_cat.values()), 4),
            "agent_total_contained_mn_Mt": agent_total,
            "inferred_share_of_contained_mn_pct": categories.get("Inferred", {}).get("share_of_contained_mn_pct", 0.0),
            "mean_uncertainty_pct": round(float(np.mean([u["resource_uncertainty_pct"] for u in per_loc])), 3),
        },
        "by_resource_category": categories,
        "uncertainty_class_counts": dict(class_counts),
        "top10_targets_uncertainty": top_unc,
        "locations": per_loc,
        "disclaimer": ("Resource categories are simulated JORC-inspired labels — NOT JORC-compliant. "
                       "Ranges are illustrative only."),
    }
