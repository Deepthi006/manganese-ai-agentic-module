"""
decision_engine/engine.py
==========================
Stage 5 — Decision Engine.

Consumes a Stage 4 orchestration result (live or saved JSON) and produces:
  - ranked exploration targets with full scoring breakdowns
  - separate geological prospectivity and strategic priority scores
  - resource uncertainty assessment
  - independent production risk report
  - evidence-based recommendations
  - weight / supply-interpretation sensitivity and Stage 4 comparison

SAFETY: Every target and recommendation requires human geological review.
This engine never authorises drilling or any field activity.

USAGE
-----
    from decision_engine.engine import DecisionEngine
    engine = DecisionEngine.from_orchestrator()            # runs Stage 4 on the 500-row dataset
    report = engine.run()
    engine.save_report(report)

    engine = DecisionEngine.from_report_file("outputs/reports/orchestration_report_X.json")
"""

from __future__ import annotations

import json
import logging
import pathlib
from collections import Counter
from datetime import datetime, timezone
from typing import Optional

import pandas as pd

from decision_engine.config import DecisionConfig, get_config
from decision_engine.inputs import DecisionInputs, build_inputs, load_stage4_report
from decision_engine.recommendations import build_recommendations
from decision_engine.risk_report import build_risk_report
from decision_engine.scoring import HUMAN_REVIEW_STATEMENT, score_locations
from decision_engine.sensitivity import (
    compare_with_stage4, supply_effect_sensitivity, weight_sensitivity,
)
from decision_engine.uncertainty import assess_uncertainty

logger = logging.getLogger("decision_engine")

ENGINE_VERSION = "1.0.0"
BASE_DIR    = pathlib.Path(__file__).resolve().parent.parent
OUTPUT_DIR  = BASE_DIR / "outputs" / "decision_engine"

DISCLAIMER = (
    "Generated from SIMULATED data for academic demonstration. Scoring weights are INITIAL "
    "EXPERIMENTAL values, not scientifically validated. This report does NOT constitute "
    "geological advice, resource certification, or drilling authorisation."
)

CSV_COLUMNS = [
    "rank", "location_id", "geological_zone", "rock_type", "exploration_stage",
    "strategic_priority_score", "geological_prospectivity_score", "geological_rank",
    "score_tier", "final_tier",
    "geological_potential_pts", "resource_quality_pts", "resource_confidence_pts",
    "production_supply_risk_pts",
    "manganese_grade_pct", "prospectivity_score", "contained_mn_Mt",
    "resource_category", "resource_uncertainty_pct",
    "risk_level", "agent_risk_score", "supply_shortage_points", "operational_data_risk_points",
    "supply_gap_kt_yr", "human_review_required", "drilling_authorised",
]


class DecisionEngine:
    """Stage 5 Decision Engine — wraps Stage 4 results; never modifies them."""

    def __init__(
        self,
        pipeline_result: dict,
        config: Optional[DecisionConfig] = None,
        dataframe: Optional[pd.DataFrame] = None,
        dataset_path: Optional[str | pathlib.Path] = None,
    ):
        self.config = (config or get_config()).validate()
        self.pipeline_result = pipeline_result
        self.inputs: DecisionInputs = build_inputs(pipeline_result, dataframe, dataset_path)

    # ── Constructors ───────────────────────────────────────────────────
    @classmethod
    def from_orchestrator(
        cls,
        dataset_path: Optional[str | pathlib.Path] = None,
        dataframe: Optional[pd.DataFrame] = None,
        config: Optional[DecisionConfig] = None,
        run_id: Optional[str] = None,
    ) -> "DecisionEngine":
        """Run the existing Stage 4 orchestrator, then build the engine from its result."""
        from engine.orchestrator import ManganeseOrchestrator
        orch = ManganeseOrchestrator(dataset_path=dataset_path, dataframe=dataframe, run_id=run_id)
        result = orch.run()
        return cls(result, config=config, dataframe=dataframe,
                   dataset_path=None if dataframe is not None else orch.dataset_path)

    @classmethod
    def from_report_file(
        cls,
        path: str | pathlib.Path,
        config: Optional[DecisionConfig] = None,
        dataset_path: Optional[str | pathlib.Path] = None,
    ) -> "DecisionEngine":
        return cls(load_stage4_report(path), config=config, dataset_path=dataset_path)

    # ── Main ───────────────────────────────────────────────────────────
    def run(self) -> dict:
        cfg = self.config
        inp = self.inputs
        logger.info("Decision Engine: scoring %d locations (scenario=%s, supply_effect=%s)",
                    len(inp.locations), cfg.scenario_name, cfg.supply_shortage_effect)

        targets = score_locations(inp, cfg)
        uncertainty = assess_uncertainty(targets, inp.resource)
        risk = build_risk_report(targets, inp.risk, cfg.supply_shortage_effect, cfg.promising_threshold)
        sensitivity = {
            "weights": weight_sensitivity(targets, cfg),
            "supply_shortage_interpretation": supply_effect_sensitivity(inp, cfg, targets),
        }
        stage4_cmp = compare_with_stage4(targets, inp.decision_stage4)
        recs = build_recommendations(targets, uncertainty, risk, sensitivity, stage4_cmp,
                                     inp.geological, inp.resource, cfg)

        tier_counts = Counter(t["final_tier"] for t in targets)
        scores = [t["strategic_priority_score"] for t in targets]
        geo_scores = [t["geological_prospectivity_score"] for t in targets]

        return {
            "report_metadata": {
                "stage": "Stage 5 — Decision Engine",
                "engine_version": ENGINE_VERSION,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "stage4_run_id": inp.run_id,
                "stage4_status": inp.stage4_status,
                "dataset": inp.dataset_path,
                "data_source_values": inp.data_source_values,
                "locations_scored": len(targets),
                "disclaimer": DISCLAIMER,
            },
            "configuration": {
                **cfg.to_dict(),
                "weights_status": cfg.weights_status,
            },
            "human_review": {
                "mandatory": True,
                "drilling_authorised": False,
                "statement": HUMAN_REVIEW_STATEMENT,
                "targets_flagged_review_required": tier_counts.get("REVIEW_REQUIRED", 0),
            },
            "summary": {
                "tier_counts": dict(tier_counts),
                "strategic_priority": {
                    "mean": round(sum(scores) / len(scores), 3),
                    "max": max(scores), "min": min(scores),
                },
                "geological_prospectivity": {
                    "mean": round(sum(geo_scores) / len(geo_scores), 3),
                    "max": max(geo_scores), "min": min(geo_scores),
                },
                "top_target": targets[0]["location_id"],
                "top_geological_target": min(targets, key=lambda t: t["geological_rank"])["location_id"],
            },
            "ranked_targets": targets,
            "resource_uncertainty": uncertainty,
            "production_risk_report": risk,
            "recommendations": recs,
            "sensitivity_analysis": sensitivity,
            "stage4_comparison": stage4_cmp,
        }

    # ── Persistence ────────────────────────────────────────────────────
    @staticmethod
    def save_report(report: dict, output_dir: Optional[str | pathlib.Path] = None) -> dict:
        """Write the JSON report and a ranked-targets CSV. Returns their paths."""
        out = pathlib.Path(output_dir) if output_dir else OUTPUT_DIR
        out.mkdir(parents=True, exist_ok=True)
        run_id = report["report_metadata"]["stage4_run_id"]
        scenario = report["configuration"]["scenario_name"]
        stem = f"{run_id}_{scenario}"

        json_path = out / f"decision_report_{stem}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, default=str)

        csv_path = out / f"ranked_targets_{stem}.csv"
        targets_to_frame(report["ranked_targets"]).to_csv(csv_path, index=False)
        logger.info("Decision report saved → %s", json_path)
        return {"json": json_path, "csv": csv_path}


def targets_to_frame(targets: list[dict]) -> pd.DataFrame:
    rows = []
    for t in targets:
        bd, ev, pr = t["score_breakdown"], t["evidence"], t["production_risk"]
        rows.append({
            "rank": t["rank"], "location_id": t["location_id"],
            "geological_zone": t["geological_zone"], "rock_type": t["rock_type"],
            "exploration_stage": t["exploration_stage"],
            "strategic_priority_score": t["strategic_priority_score"],
            "geological_prospectivity_score": t["geological_prospectivity_score"],
            "geological_rank": t["geological_rank"],
            "score_tier": t["score_tier"], "final_tier": t["final_tier"],
            "geological_potential_pts": bd["geological_potential"]["contribution_points"],
            "resource_quality_pts": bd["resource_quality"]["contribution_points"],
            "resource_confidence_pts": bd["resource_confidence"]["contribution_points"],
            "production_supply_risk_pts": bd["production_supply_risk"]["contribution_points"],
            "manganese_grade_pct": ev["manganese_grade_pct"],
            "prospectivity_score": ev["prospectivity_score"],
            "contained_mn_Mt": ev["contained_mn_Mt"],
            "resource_category": ev["resource_category"],
            "resource_uncertainty_pct": ev["resource_uncertainty_pct"],
            "risk_level": pr.get("risk_level"),
            "agent_risk_score": pr.get("agent_risk_score"),
            "supply_shortage_points": pr.get("supply_shortage_points"),
            "operational_data_risk_points": pr.get("operational_data_risk_points"),
            "supply_gap_kt_yr": pr.get("supply_gap_kt_yr"),
            "human_review_required": t["human_review_required"],
            "drilling_authorised": t["drilling_authorised"],
        })
    return pd.DataFrame(rows, columns=CSV_COLUMNS)


def print_decision_summary(report: dict, top: int = 10) -> None:
    sep = "=" * 72
    md, sm = report["report_metadata"], report["summary"]
    print(f"\n{sep}\n  MANGANESE AI — STAGE 5 DECISION ENGINE SUMMARY\n{sep}")
    print(f"  Stage 4 run : {md['stage4_run_id']}  ({md['stage4_status']})")
    print(f"  Scenario    : {report['configuration']['scenario_name']}  "
          f"| supply shortage effect: {report['configuration']['supply_shortage_effect']}")
    print(f"  Weights     : {report['configuration']['criterion_weights']}")
    print(f"  NOTE        : {report['configuration']['weights_status']}")
    print(f"  Locations   : {md['locations_scored']}")
    print(f"  Tiers       : {sm['tier_counts']}")
    print(f"  Strategic   : mean {sm['strategic_priority']['mean']:.1f}  max {sm['strategic_priority']['max']:.1f}")
    print(f"  Geological  : mean {sm['geological_prospectivity']['mean']:.1f}  max {sm['geological_prospectivity']['max']:.1f}")
    print(f"\n  TOP {top} TARGETS")
    print(f"  {'#':>3}  {'Location':<12} {'Zone':<20} {'Strat':>6} {'Geo':>6}  {'Tier':<16} {'Risk':<8}")
    for t in report["ranked_targets"][:top]:
        print(f"  {t['rank']:>3}  {t['location_id']:<12} {t['geological_zone']:<20} "
              f"{t['strategic_priority_score']:>6.1f} {t['geological_prospectivity_score']:>6.1f}  "
              f"{t['final_tier']:<16} {str(t['production_risk'].get('risk_level')):<8}")
    sw = report["sensitivity_analysis"]["weights"]
    print(f"\n  Sensitivity : robustness {sw['robustness']} (min Spearman {sw['min_spearman']}, "
          f"min top-10 overlap {sw['min_top10_overlap']})")
    cmp = report["stage4_comparison"]
    if cmp.get("available"):
        print(f"  vs Stage 4  : Spearman {cmp['spearman_rank_correlation']}, top-10 overlap {cmp['top10_overlap']}/10")
    print(f"\n  {report['human_review']['statement']}\n{sep}")
