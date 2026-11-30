"""
dashboard/services/report_service.py
=====================================
Read-only views over Stage 4 / Stage 5 results and download payload builders.
All numbers come from the existing reports — nothing is recalculated.
"""

from __future__ import annotations

import json
from typing import Optional

import pandas as pd

from dashboard.services import BASE_DIR  # noqa: F401  (ensures project root on sys.path)
from decision_engine.engine import targets_to_frame
from decision_engine.recommendations import target_card

from dashboard.services.analysis_service import AGENT_STEPS, AnalysisBundle


# ---------------------------------------------------------------------------
# Stage 4 views
# ---------------------------------------------------------------------------
def step_outputs(pipeline_result: Optional[dict], step: str) -> dict:
    step_data = (pipeline_result or {}).get("pipeline_steps", {}).get(step, {})
    return step_data.get("outputs") or {}


def agent_status_table(pipeline_result: Optional[dict]) -> pd.DataFrame:
    """Status of all six agents (NOT_RUN when the pipeline halted before them)."""
    steps = (pipeline_result or {}).get("pipeline_steps", {})
    rows = []
    for key, name in AGENT_STEPS:
        s = steps.get(key)
        rows.append({
            "step": key,
            "agent": s.get("agent_name", name) if s else name,
            "status": s.get("status", "UNKNOWN") if s else "NOT_RUN",
            "duration_s": s.get("duration_s") if s else None,
            "errors": len(s.get("errors", [])) if s else 0,
            "warnings": len(s.get("warnings", [])) if s else 0,
            "timestamp": s.get("timestamp") if s else None,
        })
    return pd.DataFrame(rows)


def audit_log_frame(pipeline_result: Optional[dict]) -> pd.DataFrame:
    log = (pipeline_result or {}).get("audit_log", [])
    if not log:
        return pd.DataFrame(columns=["agent_name", "status", "timestamp", "duration_s", "errors"])
    df = pd.DataFrame(log)
    df["errors"] = df["errors"].apply(lambda e: "; ".join(map(str, e))[:300] if e else "")
    df["output_summary"] = df["output_summary"].apply(lambda d: json.dumps(d, default=str)[:400])
    df["input_summary"] = df["input_summary"].apply(lambda d: json.dumps(d, default=str)[:300])
    return df


def location_frame(pipeline_result: Optional[dict], step: str, key: str) -> pd.DataFrame:
    return pd.DataFrame(step_outputs(pipeline_result, step).get(key, []))


# ---------------------------------------------------------------------------
# Stage 5 views
# ---------------------------------------------------------------------------
def ranked_frame(decision_report: Optional[dict]) -> pd.DataFrame:
    if not decision_report:
        return pd.DataFrame()
    df = targets_to_frame(decision_report.get("ranked_targets", []))
    unc = {u["location_id"]: u for u in decision_report.get("resource_uncertainty", {}).get("locations", [])}
    df["uncertainty_class"] = df["location_id"].map(lambda i: unc.get(i, {}).get("uncertainty_class"))
    return df


def uncertainty_frame(decision_report: Optional[dict]) -> pd.DataFrame:
    rows = []
    for u in (decision_report or {}).get("resource_uncertainty", {}).get("locations", []):
        rows.append({
            "location_id": u["location_id"], "resource_category": u["resource_category"],
            "uncertainty_pct": u["resource_uncertainty_pct"], "uncertainty_class": u["uncertainty_class"],
            "stage_confidence_factor": u["stage_confidence_factor"],
            "tonnage_low_Mt": u["tonnage_Mt_range"]["low"], "tonnage_base_Mt": u["tonnage_Mt_range"]["base"],
            "tonnage_high_Mt": u["tonnage_Mt_range"]["high"],
            "contained_mn_low_Mt": u["contained_mn_Mt_range"]["low"],
            "contained_mn_base_Mt": u["contained_mn_Mt_range"]["base"],
            "contained_mn_high_Mt": u["contained_mn_Mt_range"]["high"],
        })
    return pd.DataFrame(rows)


def target_by_id(decision_report: Optional[dict], location_id: str) -> Optional[dict]:
    for t in (decision_report or {}).get("ranked_targets", []):
        if t["location_id"] == location_id:
            return t
    return None


def explanation_for(decision_report: Optional[dict], location_id: str) -> Optional[dict]:
    """Recommendation card for any target — reuses Stage 5 target_card()."""
    for c in (decision_report or {}).get("recommendations", {}).get("target_recommendations", []):
        if c["location_id"] == location_id:
            return c
    t = target_by_id(decision_report, location_id)
    return target_card(t) if t else None


def missing_evidence_frame(decision_report: Optional[dict]) -> pd.DataFrame:
    rows = [
        {"rank": t["rank"], "location_id": t["location_id"], "final_tier": t["final_tier"],
         "missing_evidence": ", ".join(t["missing_evidence"]), "gating_reasons": " ".join(t["gating_reasons"])}
        for t in (decision_report or {}).get("ranked_targets", [])
        if t["missing_evidence"] or t["gating_reasons"]
    ]
    return pd.DataFrame(rows, columns=["rank", "location_id", "final_tier", "missing_evidence", "gating_reasons"])


def warnings_list(bundle: AnalysisBundle) -> list[dict]:
    """
    Critic-style warnings gathered from existing outputs. The project has no
    dedicated critic agent; warnings come from validation, Stage 5 gating,
    the Recommendation Agent's risk alerts and caveats, and run errors.
    """
    out = []
    val = step_outputs(bundle.pipeline_result, "step1_validation")
    for w in val.get("validation_warnings", []):
        out.append({"source": "Data Validation Agent", "severity": "WARNING", "message": w})
    for w in val.get("logic_violations", []):
        out.append({"source": "Data Validation Agent", "severity": "WARNING", "message": w})
    rec = step_outputs(bundle.pipeline_result, "step4_recommendation")
    for a in rec.get("risk_alerts", []):
        out.append({"source": "Recommendation Agent (Stage 4)", "severity": "ALERT", "message": a})
    for t in (bundle.decision_report or {}).get("ranked_targets", []):
        for g in t["gating_reasons"]:
            out.append({"source": "Decision Engine gating", "severity": "REVIEW", "message": f"{t['location_id']}: {g}"})
    for e in bundle.errors:
        out.append({"source": "Dashboard run", "severity": "ERROR", "message": e})
    return out


# ---------------------------------------------------------------------------
# Download payloads
# ---------------------------------------------------------------------------
def json_bytes(obj) -> bytes:
    return json.dumps(obj, indent=2, default=str).encode("utf-8")


def ranked_targets_csv(decision_report: dict) -> bytes:
    return targets_to_frame(decision_report["ranked_targets"]).to_csv(index=False).encode("utf-8")


def summary_markdown(bundle: AnalysisBundle, review_counts: Optional[dict] = None) -> str:
    """Plain-text (Markdown) executive summary built only from report values."""
    pr, dr = bundle.pipeline_result or {}, bundle.decision_report or {}
    fr = pr.get("final_report", {})
    lines = [
        "# Manganese Exploration Intelligence System — Summary",
        "",
        f"- Dataset: {bundle.dataset_label}",
        f"- Stage 4 run: {pr.get('run_id')} ({pr.get('status')})",
        f"- Generated: {dr.get('report_metadata', {}).get('generated_at')}",
        "",
        "> " + dr.get("report_metadata", {}).get("disclaimer", "SIMULATED data — academic demonstration."),
        "",
        "## Stage 4 agents",
    ]
    for _, r in agent_status_table(pr).iterrows():
        lines.append(f"- {r['agent']}: {r['status']}")
    val = fr.get("data_validation", {})
    lines += ["", f"Data quality score: {val.get('quality_score')}% ({val.get('total_rows')} rows)", ""]
    if dr:
        sm = dr["summary"]
        lines += [
            "## Stage 5 decision summary",
            f"- Tier counts: {sm['tier_counts']}",
            f"- Strategic priority: mean {sm['strategic_priority']['mean']}, max {sm['strategic_priority']['max']}",
            f"- Weights ({dr['configuration']['weights_status']}): {dr['configuration']['criterion_weights']}",
            f"- Supply shortage effect: {dr['configuration']['supply_shortage_effect']}",
            "",
            "## Top 10 targets",
            "| Rank | Location | Zone | Strategic | Geological | Tier | Risk |",
            "|---|---|---|---|---|---|---|",
        ]
        for t in dr["ranked_targets"][:10]:
            lines.append(f"| {t['rank']} | {t['location_id']} | {t['geological_zone']} | "
                         f"{t['strategic_priority_score']:.1f} | {t['geological_prospectivity_score']:.1f} | "
                         f"{t['final_tier']} | {t['production_risk'].get('risk_level')} |")
        lines += ["", "## Portfolio recommendations"]
        for r in dr["recommendations"]["portfolio_recommendations"]:
            lines.append(f"- **{r['id']}** {r['text']}")
    if review_counts:
        lines += ["", "## Human review status", *[f"- {k}: {v}" for k, v in review_counts.items()]]
    lines += ["", "**Human geological review is mandatory. Drilling is NOT authorised by this system.**"]
    return "\n".join(lines)
