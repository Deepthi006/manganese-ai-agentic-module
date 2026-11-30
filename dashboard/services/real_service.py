"""
dashboard/services/real_service.py
===================================
Runs the six agents in REAL_BHARVELI mode (via the existing orchestrator) and the real-mode
Decision Engine, and builds the reports/downloads for the dashboard. No simulated data is
read here. Outputs are saved (optionally) to outputs/real_bharveli/, never to the simulated
report folders.
"""

from __future__ import annotations

import json
import logging
import pathlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import pandas as pd

from dashboard.services import BASE_DIR

REAL_OUT_DIR = BASE_DIR / "outputs" / "real_bharveli"


@dataclass
class RealBundle:
    pipeline_result: Optional[dict]
    decision_report: Optional[dict]
    dataset: object = None                # integration.bharveli_adapter.BharveliDataset
    scenario: str = "baseline"
    source: str = "live run"
    run_log: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    report_paths: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return bool(self.pipeline_result) and self.pipeline_result.get("status") in ("SUCCESS", "PARTIAL") \
            and self.decision_report is not None

    @property
    def run_id(self) -> Optional[str]:
        return (self.pipeline_result or {}).get("run_id")

    def outputs(self, step: str) -> dict:
        s = ((self.pipeline_result or {}).get("pipeline_steps") or {}).get(step) or {}
        return s.get("outputs") or {}


class _ListHandler(logging.Handler):
    def __init__(self, sink: list):
        super().__init__(logging.INFO)
        self.sink = sink

    def emit(self, record):
        self.sink.append(f"{datetime.fromtimestamp(record.created).strftime('%H:%M:%S')} "
                         f"[{record.levelname}] {record.name}: {record.getMessage()}")


def run_real_analysis(scenario: str = "baseline", save: bool = False,
                      team_data_dir: Optional[pathlib.Path] = None, run_id: Optional[str] = None) -> RealBundle:
    """Six agents (REAL_BHARVELI) -> RealDecisionEngine. Never raises for data problems: errors are returned."""
    from decision_engine.real_mode import RealDecisionEngine, RealDecisionError
    from engine.orchestrator import ManganeseOrchestrator, save_real_report

    log: list = []
    handler = _ListHandler(log)
    loggers = [logging.getLogger(n) for n in ("orchestrator", "agents")]
    old_levels = {lg: lg.level for lg in loggers}   # capture INFO regardless of global logging setup
    for lg in loggers:
        lg.addHandler(handler)
        lg.setLevel(logging.INFO)
    try:
        rid = run_id or "REAL-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        orch = ManganeseOrchestrator(mode="REAL_BHARVELI", team_data_dir=team_data_dir, run_id=rid)
        pr = orch.run()
        bundle = RealBundle(pr, None, getattr(orch, "real_dataset", None), scenario, run_log=log)
        if pr.get("status") not in ("SUCCESS", "PARTIAL"):
            bundle.errors.append(f"Real orchestration status {pr.get('status')}: {pr.get('error')}")
            return bundle
        try:
            bundle.decision_report = RealDecisionEngine(pr, scenario=scenario).run()
        except RealDecisionError as exc:
            bundle.errors.append(f"Real Decision Engine error: {exc}")
        if save and bundle.decision_report:
            bundle.report_paths = save_real_outputs(bundle)
        return bundle
    finally:
        for lg in loggers:
            lg.removeHandler(handler)
            lg.setLevel(old_levels[lg])


def rescore(bundle: RealBundle, scenario: str) -> dict:
    from decision_engine.real_mode import RealDecisionEngine
    return RealDecisionEngine(bundle.pipeline_result, scenario=scenario).run()


# ---------------------------------------------------------------------------
# Frames for charts / tables / downloads
# ---------------------------------------------------------------------------
def ranked_frame(decision_report: Optional[dict]) -> pd.DataFrame:
    rows = []
    for t in (decision_report or {}).get("ranked_targets", []):
        m = t["rank_stability"]
        rows.append({"rank": t["rank"], "target_id": t["target_id"], "decision_tier": t["decision_tier"],
                     "composite_score": t["composite_score"], "prospectivity": t["prospectivity"],
                     "uncertainty": t["uncertainty"], "median_mc_rank": m["median_rank"],
                     "rank_p05": m["rank_p05"], "rank_p95": m["rank_p95"], "top5_frequency": m["top5_frequency"],
                     "rank_uncertain": t["rank_uncertain"], "area_ha": t["area_ha"],
                     "dist_to_known_working_m": t["dist_to_known_working_m"],
                     "centroid_lon": t["centroid"][0], "centroid_lat": t["centroid"][1],
                     "recommended_action": t["recommended_action"], "review_status": t["review_status"],
                     "drilling_authorised": t["drilling_authorised"], "reserve_status": t["reserve_status"],
                     **{f"contrib_{k}": v for k, v in t["contributions"].items()}})
    return pd.DataFrame(rows)


def trace_frame(pipeline_result: Optional[dict]) -> pd.DataFrame:
    """One row per executed agent: start time, duration, status, attempts, dependencies."""
    rows = []
    for key, s in ((pipeline_result or {}).get("pipeline_steps") or {}).items():
        start = pd.to_datetime(s.get("timestamp"), utc=True, errors="coerce")
        dur = float(s.get("duration_s") or 0)
        rows.append({"step": key, "agent": s.get("agent_name"), "status": s.get("status"),
                     "start": start, "end": start + pd.Timedelta(seconds=dur) if pd.notna(start) else pd.NaT,
                     "duration_s": dur, "attempts": s.get("attempts", 1),
                     "depends_on": ", ".join(s.get("depends_on") or []) or "—",
                     "dependencies_met": s.get("dependencies_met"),
                     "warnings": len(s.get("warnings") or []), "errors": len(s.get("errors") or []),
                     "input_summary": json.dumps(s.get("input_summary") or {}, default=str)})
    return pd.DataFrame(rows).sort_values("start").reset_index(drop=True) if rows else pd.DataFrame()


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
def build_markdown_report(bundle: RealBundle) -> str:
    """Real-data demonstration report generated only from actual agent outputs."""
    pr, de = bundle.pipeline_result or {}, bundle.decision_report or {}
    val, geo = bundle.outputs("step1_validation"), bundle.outputs("step2_geological")
    res, risk = bundle.outputs("step2_resource"), bundle.outputs("step2_risk")
    rec = bundle.outputs("step4_recommendation")
    prov = pr.get("provenance", {})
    L = ["# Real Bharveli Exploration — Agent Analysis Report", "",
         f"_Run `{pr.get('run_id')}` · generated {de.get('generated_at', '')} · scenario `{de.get('scenario')}`_", "",
         "> **REAL BHARVELI DATA.** Scores are relative, uncalibrated prospectivity percentiles from the team "
         "satellite model — not probabilities of manganese. Targets are hypotheses, not reserves. No grade, "
         "tonnage or reserve is estimated. Every target requires human geological review; no drilling is authorised.", "",
         "## 1. Data and provenance", "",
         f"- Source: `{prov.get('source_file_relative')}` (read-only), SHA-256 `{prov.get('source_sha256')}`",
         f"- Study area `{prov.get('study_area_id')}`, model `{prov.get('model_version')}`, data `{prov.get('dataset_version')}`",
         f"- Targets valid / excluded: {prov.get('n_targets_valid')} / {prov.get('n_targets_excluded')}",
         f"- Team model confidence: {prov.get('model_confidence')}", "",
         "## 2. Agent execution", "",
         "| Step | Agent | Status | Duration (s) | Attempts | Dependencies met |", "|---|---|---|---|---|---|"]
    for k, s in (pr.get("pipeline_steps") or {}).items():
        L.append(f"| {k} | {s.get('agent_name')} | {s.get('status')} | {s.get('duration_s')} | {s.get('attempts')} | {s.get('dependencies_met')} |")
    L += ["", f"Overall orchestration status: **{pr.get('status')}** (PARTIAL = some evidence is unavailable, "
          "reported honestly by the Resource and Production Risk agents).", "",
          "## 3. Data validation (Agent 1)", "",
          f"- Quality score: **{val.get('quality_score')}** / 100 — method: {val.get('quality_score_method')}",
          f"- Team QC: {(val.get('team_qc') or {}).get('overall')}; failed: {list(((val.get('team_qc') or {}).get('failed') or {}).keys())}",
          f"- Field completeness (%): {val.get('field_completeness_pct')}", "",
          "| Evidence | Status |", "|---|---|",
          *[f"| {k} | {v} |" for k, v in (val.get("evidence_availability") or {}).items()], "",
          "## 4. Geological analysis (Agent 2)", "", geo.get("overall_geological_summary", ""), "",
          f"Modality share of |SHAP|: {geo.get('modality_importance_share')}", "", f"_{geo.get('shap_note', '')}_", "",
          "| Feature | Modality | Mean |SHAP| | Targets | +/− |", "|---|---|---|---|---|",
          *[f"| {f['feature']} | {f['modality']} | {f['mean_abs_shap']} | {f['n_targets']} | {f['n_positive']}/{f['n_negative']} |"
            for f in (geo.get("feature_importance") or [])[:10]], "",
          "## 5. Resource assessment (Agent 3)", "",
          f"Status: **{res.get('assessment_status')}** — {res.get('disclaimer')}", "",
          "## 6. Production risk (Agent 4)", "",
          "Target-level production risk: **NOT APPLICABLE** (undeveloped targets). Simulated production data not used.", "",
          f"Official national supply context: {risk.get('interpretation')}", "",
          "## 7. Decision Engine ranking (Agent 5 + real-mode Decision Engine)", "",
          f"Weights: {de.get('weights')}", "", f"Uncertainty: {(de.get('uncertainty') or {}).get('method')}", "",
          "| Rank | Target | Tier | Composite | Prospectivity | Uncertainty | MC rank 5–95 % | Top-5 freq. | Distance (m) | Action |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for t in de.get("ranked_targets", []):
        m = t["rank_stability"]
        L.append(f"| {t['rank']} | {t['target_id']} | {t['decision_tier']} | {t['composite_score']:.4f} | "
                 f"{t['prospectivity']:.4f} | {t['uncertainty']:.4f} | {m['rank_p05']}–{m['rank_p95']} | "
                 f"{m['top5_frequency']:.2f} | {t['dist_to_known_working_m']:.0f} | {t['recommended_action']} |")
    sens = de.get("sensitivity") or []
    if sens:
        L += ["", f"Weight sensitivity (±20 % per criterion): minimum Spearman vs baseline "
              f"{min(s['spearman_vs_baseline'] for s in sens)}; top-1 changes in "
              f"{sum(1 for s in sens if s['new_top1'] != de['summary']['top_target'])} of {len(sens)} perturbations."]
    L += ["", "**Interpretation note:** the team prospectivity scores are nearly equal (narrow range), so the composite "
          "ranking is separated mainly by distance to the known MOIL working (brownfield proximity) and by the two "
          "sub-scores. This is a deliberate, documented brownfield preference — change the weights to test it.", "",
          "## 8. Recommendations (Agent 6)", "", rec.get("executive_summary", ""), ""]
    for r in (rec.get("target_recommendations") or [])[:5]:
        L += [f"### {r['target_id']} — {r['action']}" + (f" (+ {', '.join(r['additional_actions'])})" if r["additional_actions"] else ""),
              "", r["recommendation"], "", *[f"- {e}" for e in r["supporting_evidence"]],
              *(["- Cautions: " + "; ".join(r["cautions"])] if r["cautions"] else []), ""]
    L += ["## 9. Limitations", "", *[f"- {x}" for x in rec.get("limitations_and_caveats", [])], "",
          "## 10. Safety", "", de.get("safety_statement", ""), ""]
    return "\n".join(L)


def save_real_outputs(bundle: RealBundle, out_dir: Optional[pathlib.Path] = None) -> dict:
    from engine.orchestrator import save_real_report
    out = pathlib.Path(out_dir) if out_dir else REAL_OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    rid = bundle.run_id
    paths = {"orchestration": save_real_report(bundle.pipeline_result, rid, out)}
    p = out / f"real_decision_report_{rid}_{bundle.scenario}.json"
    p.write_text(json.dumps(bundle.decision_report, indent=2, default=str), encoding="utf-8")
    paths["decision"] = p
    p = out / f"real_ranked_targets_{rid}_{bundle.scenario}.csv"
    ranked_frame(bundle.decision_report).to_csv(p, index=False)
    paths["ranked_csv"] = p
    p = out / f"real_analysis_report_{rid}.md"
    p.write_text(build_markdown_report(bundle), encoding="utf-8")
    paths["markdown"] = p
    return {k: str(v) for k, v in paths.items()}
