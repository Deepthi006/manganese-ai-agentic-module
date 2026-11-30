"""
engine/orchestrator.py
=======================
Stage 4 — Agent Orchestration Engine

Central coordinator that runs all six specialist agents in the correct
dependency order and assembles the final structured report.

EXECUTION ORDER
---------------
Step 1 (CRITICAL):  Data Validation Agent
Step 2 (PARALLEL):  Geological Analysis Agent
                    Resource Assessment Agent
                    Production Risk Assessment Agent
Step 3 (SERIAL):    Exploration Decision Agent  (uses Steps 1 & 2 outputs)
Step 4 (SERIAL):    Recommendation Agent         (uses all prior outputs)

SAFETY CLAUSE
-------------
This orchestrator does NOT authorise any drilling or field operation.
All outputs are decision-support data requiring human geological review.

USAGE
------
  # Run with default simulated dataset:
  python engine/orchestrator.py

  # Run with a custom CSV:
  python engine/orchestrator.py --dataset path/to/data.csv

  # Suppress writing the JSON report:
  python engine/orchestrator.py --no-report

  # Import and call programmatically:
  from engine.orchestrator import ManganeseOrchestrator
  orch = ManganeseOrchestrator()
  result = orch.run()
"""

import argparse
import json
import logging
import pathlib
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Optional

import pandas as pd

# Allow project root on sys.path when run as script
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from agents.modes import REAL_BHARVELI, SIMULATED, SYNTHETIC, mode_from_dataframe
from agents import (
    DataValidationAgent,
    GeologicalAnalysisAgent,
    ResourceAssessmentAgent,
    ProductionRiskAgent,
    ExplorationDecisionAgent,
    RecommendationAgent,
    AgentResult,
    ValidationError,
    AgentError,
)

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("orchestrator")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR         = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_DATASET  = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"
REPORTS_DIR      = BASE_DIR / "outputs" / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
REAL_REPORTS_DIR = BASE_DIR / "outputs" / "real_bharveli"   # kept apart from simulated reports
ORCHESTRATOR_VERSION = "2.0.0"


def project_relative(path) -> str:
    """Portable path for reports: POSIX path relative to the project root when inside it, else as given."""
    p = pathlib.Path(path)
    try:
        return p.resolve().relative_to(BASE_DIR.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)

# Declared step dependencies (a step consumes the outputs of the steps it depends on).
STEP_DEPENDENCIES = {
    "step1_validation":     [],
    "step2_geological":     ["step1_validation"],
    "step2_resource":       ["step1_validation"],
    "step2_risk":           ["step1_validation"],
    "step3_decision":       ["step1_validation", "step2_geological", "step2_resource", "step2_risk"],
    "step4_recommendation": ["step1_validation", "step2_geological", "step2_resource", "step2_risk", "step3_decision"],
}


# ---------------------------------------------------------------------------
# Audit Log Entry
# ---------------------------------------------------------------------------
def _audit_entry(
    agent_name: str,
    status: str,
    input_summary: dict,
    output_summary: dict,
    errors: list,
    duration_s: float,
    timestamp: str,
) -> dict:
    """Create a single audit log record."""
    return {
        "agent_name":     agent_name,
        "status":         status,
        "timestamp":      timestamp,
        "duration_s":     duration_s,
        "input_summary":  input_summary,
        "output_summary": output_summary,
        "errors":         errors,
    }


def _result_to_audit(result: AgentResult) -> dict:
    """Convert an AgentResult into an audit log entry."""
    # Build a lightweight output summary (avoid dumping full data)
    out = result.outputs
    output_summary = {}
    for key, val in out.items():
        if isinstance(val, (str, int, float, bool)):
            output_summary[key] = val
        elif isinstance(val, list):
            output_summary[f"{key}_count"] = len(val)
        elif isinstance(val, dict):
            output_summary[f"{key}_keys"] = list(val.keys())[:5]

    return _audit_entry(
        agent_name=result.agent_name,
        status=result.status,
        input_summary=result.input_summary,
        output_summary=output_summary,
        errors=result.errors,
        duration_s=result.duration_s,
        timestamp=result.timestamp,
    )


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
class ManganeseOrchestrator:
    """
    Coordinates all six specialist agents for manganese exploration analysis.

    Parameters
    ----------
    dataset_path : str | pathlib.Path | None
        Path to the input CSV dataset. Defaults to the simulated dataset.
    dataframe    : pd.DataFrame | None
        In-memory DataFrame. If provided, overrides dataset_path.
    max_workers  : int
        Number of threads for the parallel execution step (default: 3).
    run_id       : str | None
        Optional identifier for this pipeline run (auto-generated if None).
    """

    def __init__(
        self,
        dataset_path: Optional[str | pathlib.Path] = None,
        dataframe: Optional[pd.DataFrame] = None,
        max_workers: int = 3,
        run_id: Optional[str] = None,
        mode: str = SIMULATED,
        team_data_dir: Optional[str | pathlib.Path] = None,
        max_retries: int = 1,
    ):
        self.dataset_path = pathlib.Path(dataset_path) if dataset_path else DEFAULT_DATASET
        self.dataframe    = dataframe
        self.max_workers  = max_workers
        self.run_id       = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.audit_log: list[dict] = []
        mode = str(mode).upper()
        if mode not in (SIMULATED, SYNTHETIC, REAL_BHARVELI):
            raise ValueError(f"Unknown mode {mode!r}")
        self.mode          = mode
        self.team_data_dir = team_data_dir
        self.max_retries   = max(0, int(max_retries))
        self.attempts: dict = {}

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    def run(self) -> dict:
        """
        Execute the full multi-agent pipeline.

        Returns
        -------
        dict with keys:
          run_id, status, started_at, completed_at, duration_s,
          pipeline_steps, audit_log, final_report, error (if failed)
        """
        import time
        started_at = datetime.now(timezone.utc).isoformat()
        t0         = time.perf_counter()

        logger.info("=" * 65)
        logger.info("MANGANESE AI CAPSTONE — Agent Orchestration Pipeline")
        logger.info("Run ID: %s", self.run_id)
        logger.info("Mode: %s | Dataset: %s", self.mode, "team GeoJSON (REAL_BHARVELI)" if self.mode == REAL_BHARVELI
                    else (self.dataset_path if self.dataframe is None else "<in-memory>"))
        logger.info("=" * 65)

        pipeline_result = {
            "run_id":       self.run_id,
            "status":       "RUNNING",
            "started_at":   started_at,
            "completed_at": None,
            "duration_s":   None,
            "pipeline_steps": {},
            "audit_log":    [],
            "final_report": {},
            "error":        None,
            "data_mode":    self.mode,
            "orchestrator_version": ORCHESTRATOR_VERSION,
            "step_dependencies": STEP_DEPENDENCIES,
        }

        try:
            # ── Load dataset (mode-specific) ──────────────────────────
            if self.mode == REAL_BHARVELI:
                base_inputs = self._load_real_inputs()
                pipeline_result["provenance"] = base_inputs["provenance"]
            else:
                df = self._load_dataset()
                data_mode = mode_from_dataframe(df)
                pipeline_result["data_mode"] = data_mode
                base_inputs = {
                    "dataframe":    df,
                    "dataset_path": project_relative(self.dataset_path) if self.dataframe is None else "<in-memory>",
                    "run_id":       self.run_id,
                    "source":       self._infer_source(df),
                    "data_mode":    data_mode,
                }
                pipeline_result["provenance"] = {"data_mode": data_mode, "source": base_inputs["source"],
                                                 "dataset": base_inputs["dataset_path"], "rows": len(df)}
            pipeline_result["execution_context"] = self._execution_context(started_at)

            # ── STEP 1: Data Validation (CRITICAL) ───────────────────
            logger.info("[STEP 1/4] Data Validation Agent (CRITICAL)")
            val_result = self._run_agent_safe(DataValidationAgent(), base_inputs, critical=True)
            pipeline_result["pipeline_steps"]["step1_validation"] = val_result.to_dict()
            self.audit_log.append(_result_to_audit(val_result))

            if val_result.status == "FAILED":
                raise ValidationError(
                    f"Data Validation Agent FAILED: {val_result.errors}. Pipeline halted."
                )
            if self.mode == REAL_BHARVELI:
                base_inputs["validated_target_ids"] = val_result.outputs.get("valid_target_ids", [])

            # ── STEP 2: Parallel analysis agents ─────────────────────
            logger.info("[STEP 2/4] Parallel analysis agents (Geological + Resource + Risk)")
            parallel_results = self._run_parallel(base_inputs)

            geo_result  = parallel_results["geological"]
            res_result  = parallel_results["resource"]
            risk_result = parallel_results["risk"]

            for key, result in parallel_results.items():
                pipeline_result["pipeline_steps"][f"step2_{key}"] = result.to_dict()
                self.audit_log.append(_result_to_audit(result))

            # ── STEP 3: Exploration Decision Agent ────────────────────
            logger.info("[STEP 3/4] Exploration Decision Agent")
            decision_inputs = {
                **base_inputs,
                "geological_analysis_outputs":  geo_result.outputs  if geo_result.is_ok()  else {},
                "resource_assessment_outputs":  res_result.outputs  if res_result.is_ok()  else {},
                "production_risk_outputs":      risk_result.outputs if risk_result.is_ok() else {},
                "validation_outputs":           val_result.outputs,
            }
            dec_result = self._run_agent_safe(ExplorationDecisionAgent(), decision_inputs)
            pipeline_result["pipeline_steps"]["step3_decision"] = dec_result.to_dict()
            self.audit_log.append(_result_to_audit(dec_result))

            # ── STEP 4: Recommendation Agent ──────────────────────────
            logger.info("[STEP 4/4] Recommendation and Explanation Agent")
            rec_inputs = {
                **base_inputs,
                "validation_outputs":            val_result.outputs,
                "geological_analysis_outputs":   geo_result.outputs  if geo_result.is_ok()  else {},
                "resource_assessment_outputs":   res_result.outputs  if res_result.is_ok()  else {},
                "production_risk_outputs":       risk_result.outputs if risk_result.is_ok() else {},
                "decision_outputs":              dec_result.outputs  if dec_result.is_ok()  else {},
            }
            rec_result = self._run_agent_safe(RecommendationAgent(), rec_inputs)
            pipeline_result["pipeline_steps"]["step4_recommendation"] = rec_result.to_dict()
            self.audit_log.append(_result_to_audit(rec_result))

            # ── Assemble final report ─────────────────────────────────
            assemble = self._assemble_real_report if self.mode == REAL_BHARVELI else self._assemble_report
            final_report = assemble(
                val_result, geo_result, res_result, risk_result, dec_result, rec_result
            )
            pipeline_result["final_report"] = final_report
            pipeline_result["status"]       = self._overall_status(pipeline_result["pipeline_steps"])
            if self.mode == REAL_BHARVELI and pipeline_result["status"] == "SUCCESS" and any(
                    v.get("status") == "PARTIAL" for v in pipeline_result["pipeline_steps"].values()):
                pipeline_result["status"] = "PARTIAL"   # honest: some evidence is unavailable

        except (ValidationError, AgentError) as exc:
            pipeline_result["status"] = "FAILED"
            pipeline_result["error"]  = str(exc)
            logger.error("Pipeline FAILED: %s", exc)

        except Exception as exc:
            pipeline_result["status"] = "ERROR"
            pipeline_result["error"]  = f"Unexpected error: {exc}\n{traceback.format_exc()}"
            logger.error("Unexpected pipeline error: %s", exc, exc_info=True)

        finally:
            for key, step in pipeline_result["pipeline_steps"].items():
                step["attempts"] = self.attempts.get(step.get("agent_name"), 1)
                deps = STEP_DEPENDENCIES.get(key, [])
                step["depends_on"] = deps
                step["dependencies_met"] = all(
                    (pipeline_result["pipeline_steps"].get(d) or {}).get("status") in ("SUCCESS", "PARTIAL") for d in deps)
            pipeline_result["audit_log"]    = self.audit_log
            pipeline_result["completed_at"] = datetime.now(timezone.utc).isoformat()
            pipeline_result["duration_s"]   = round(time.perf_counter() - t0, 4)

        logger.info(
            "Pipeline %s in %.2fs | Steps completed: %d",
            pipeline_result["status"],
            pipeline_result["duration_s"],
            len(pipeline_result["pipeline_steps"]),
        )
        return pipeline_result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _load_dataset(self) -> pd.DataFrame:
        """Load dataset from DataFrame or CSV path."""
        if self.dataframe is not None:
            logger.info("Using in-memory DataFrame (%d rows).", len(self.dataframe))
            return self.dataframe.copy()

        if not self.dataset_path.exists():
            raise FileNotFoundError(
                f"Dataset not found: {self.dataset_path}. "
                "Run data_generation/simulate_dataset.py first."
            )
        df = pd.read_csv(self.dataset_path)
        logger.info("Loaded CSV: %s (%d rows × %d cols)", self.dataset_path.name, *df.shape)
        return df

    def _run_agent_safe(
        self,
        agent,
        inputs: dict,
        critical: bool = False,
    ) -> AgentResult:
        """Run a single agent, capturing and logging any exception.

        Non-critical agents that fail with an UNEXPECTED error (not an AgentError raised on
        purpose, e.g. a missing dependency) are retried up to `max_retries` times. Attempts
        are recorded; a retried failure is never reported as success.
        """
        try:
            attempts = 1
            result = agent.run(inputs)
            while (not critical and result.status == "FAILED" and attempts <= self.max_retries
                   and any(str(e).startswith("Unexpected error") for e in result.errors)):
                logger.warning("Retrying agent '%s' after unexpected error (attempt %d).", agent.name, attempts + 1)
                attempts += 1
                result = agent.run(inputs)
            self.attempts[agent.name] = attempts
            return result
        except (ValidationError, AgentError):
            raise  # Propagate critical failures to orchestrator
        except Exception as exc:
            from agents.base_agent import AgentResult
            logger.error("Agent '%s' raised unexpected exception: %s", agent.name, exc)
            return AgentResult(
                agent_name=agent.name,
                status="FAILED",
                errors=[str(exc)],
            )

    def _run_parallel(self, base_inputs: dict) -> dict:
        """
        Execute Geological, Resource, and Risk agents in parallel threads.
        Returns dict: {geological: AgentResult, resource: AgentResult, risk: AgentResult}
        """
        agents_map = {
            "geological": GeologicalAnalysisAgent(),
            "resource":   ResourceAssessmentAgent(),
            "risk":       ProductionRiskAgent(),
        }
        results = {}

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(self._run_agent_safe, agent, base_inputs): key
                for key, agent in agents_map.items()
            }
            for future in as_completed(futures):
                key = futures[future]
                try:
                    results[key] = future.result()
                    logger.info(
                        "Parallel agent '%s' → %s (%.3fs)",
                        results[key].agent_name,
                        results[key].status,
                        results[key].duration_s,
                    )
                except Exception as exc:
                    logger.error("Parallel agent '%s' exception: %s", key, exc)
                    from agents.base_agent import AgentResult
                    results[key] = AgentResult(
                        agent_name=key,
                        status="FAILED",
                        errors=[str(exc)],
                    )
        return results

    def _assemble_report(
        self,
        val_result:  AgentResult,
        geo_result:  AgentResult,
        res_result:  AgentResult,
        risk_result: AgentResult,
        dec_result:  AgentResult,
        rec_result:  AgentResult,
    ) -> dict:
        """Build the final structured JSON report."""
        return {
            "report_metadata": {
                "run_id":       self.run_id,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "dataset":      project_relative(self.dataset_path) if self.dataframe is None else "<in-memory>",
                "disclaimer": (
                    "This report is generated from SIMULATED data for academic "
                    "demonstration. It does NOT constitute geological advice, "
                    "resource certification, or drilling authorisation."
                ),
            },
            "data_validation": {
                "status":        val_result.status,
                "quality_score": val_result.outputs.get("quality_score"),
                "total_rows":    val_result.outputs.get("total_rows"),
                "warnings_count": len(val_result.outputs.get("validation_warnings", [])),
                "critical_errors": val_result.outputs.get("critical_errors", []),
            },
            "geological_analysis": {
                "status":          geo_result.status,
                "zone_ranking":    geo_result.outputs.get("zone_ranking", []),
                "grade_distribution": geo_result.outputs.get("grade_distribution", {}),
                "high_prospectivity_zones": geo_result.outputs.get("high_prospectivity_zones", []),
                "anomalous_records_count": len(geo_result.outputs.get("anomalous_records", [])),
                "summary":         geo_result.outputs.get("overall_geological_summary", ""),
            },
            "resource_assessment": {
                "status":           res_result.status,
                "portfolio_summary": res_result.outputs.get("portfolio_summary", {}),
                "resource_category_counts": res_result.outputs.get("resource_category_counts", {}),
                "total_contained_mn_Mt": res_result.outputs.get("total_contained_mn_Mt", 0),
                "top_locations":    res_result.outputs.get("top_locations", []),
                "economic_prospects_count": len(res_result.outputs.get("economic_prospects", [])),
            },
            "production_risk": {
                "status":              risk_result.status,
                "risk_summary":        risk_result.outputs.get("risk_summary", {}),
                "risk_level_counts":   risk_result.outputs.get("risk_level_counts", {}),
                "total_supply_gap_kt_yr": risk_result.outputs.get("total_supply_gap_kt_yr", 0),
                "critical_risk_count": len(risk_result.outputs.get("critical_risk_locs", [])),
                "high_risk_count":     len(risk_result.outputs.get("high_risk_locs", [])),
            },
            "exploration_decisions": {
                "status":           dec_result.status,
                "decision_summary": dec_result.outputs.get("decision_summary", {}),
                "top_10":           dec_result.outputs.get("top_10", []),
                "tier1_count":      len(dec_result.outputs.get("tier1_locations", [])),
                "tier2_count":      len(dec_result.outputs.get("tier2_locations", [])),
                "safety_note":      dec_result.outputs.get("safety_note", ""),
            },
            "recommendations": {
                "status":                 rec_result.status,
                "executive_summary":      rec_result.outputs.get("executive_summary", ""),
                "top_location_cards":     rec_result.outputs.get("top_location_recommendations", []),
                "portfolio_actions":      rec_result.outputs.get("portfolio_recommendations", []),
                "risk_alerts":            rec_result.outputs.get("risk_alerts", []),
                "data_quality_notes":     rec_result.outputs.get("data_quality_notes", []),
                "limitations_and_caveats": rec_result.outputs.get("limitations_and_caveats", []),
            },
        }

    # ------------------------------------------------------------------
    # Mode helpers (REAL_BHARVELI + provenance)
    # ------------------------------------------------------------------
    def _infer_source(self, df: pd.DataFrame) -> str:
        """Provenance label for tabular runs (fixes the earlier case-sensitive path check)."""
        if "data_source" in df.columns:
            return mode_from_dataframe(df).lower()
        if self.dataframe is None and self.dataset_path.resolve() == DEFAULT_DATASET.resolve():
            return "simulated"
        return "external"

    def _load_real_inputs(self) -> dict:
        from integration.bharveli_adapter import AdapterError, load_bharveli
        try:
            ds = load_bharveli(self.team_data_dir)
        except AdapterError as exc:
            raise ValidationError(f"Real Bharveli data could not be loaded: {exc}") from exc
        logger.info("Loaded REAL Bharveli targets: %d valid, %d excluded (sha256 %s)",
                    len(ds.targets), len(ds.excluded), ds.provenance["source_sha256"][:16])
        self.real_dataset = ds
        return ds.to_agent_inputs(self.run_id)

    def _execution_context(self, started_at: str) -> dict:
        import platform
        agent_classes = [DataValidationAgent, GeologicalAnalysisAgent, ResourceAssessmentAgent,
                         ProductionRiskAgent, ExplorationDecisionAgent, RecommendationAgent]
        return {"run_id": self.run_id, "mode": self.mode, "started_at": started_at,
                "orchestrator_version": ORCHESTRATOR_VERSION, "python": platform.python_version(),
                "max_workers": self.max_workers, "max_retries": self.max_retries,
                "agent_versions": {a.__name__: a.VERSION for a in agent_classes},
                "execution_order": ["step1_validation (critical)",
                                    "step2_geological | step2_resource | step2_risk (parallel)",
                                    "step3_decision", "step4_recommendation"]}

    def _assemble_real_report(self, val_result, geo_result, res_result, risk_result, dec_result, rec_result) -> dict:
        ds = getattr(self, "real_dataset", None)
        return {
            "report_metadata": {
                "run_id": self.run_id, "data_mode": REAL_BHARVELI,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "source": ds.provenance["source_file_relative"] if ds else None,
                "source_sha256": ds.provenance["source_sha256"] if ds else None,
                "disclaimer": ("REAL Bharveli exploration targets (team satellite pipeline). Scores are relative, "
                               "uncalibrated prospectivity percentiles - not probabilities of manganese. No grade, "
                               "tonnage or reserve is estimated. No drilling is authorised; human review is mandatory."),
            },
            "data_validation": {"status": val_result.status, "quality_score": val_result.outputs.get("quality_score"),
                                "total_targets": val_result.outputs.get("total_rows"),
                                "team_qc": val_result.outputs.get("team_qc"),
                                "evidence_availability": val_result.outputs.get("evidence_availability")},
            "geological_analysis": {"status": geo_result.status,
                                    "summary": geo_result.outputs.get("overall_geological_summary"),
                                    "modality_importance_share": geo_result.outputs.get("modality_importance_share"),
                                    "top_features": (geo_result.outputs.get("feature_importance") or [])[:5]},
            "resource_assessment": {"status": res_result.status,
                                    "assessment_status": res_result.outputs.get("assessment_status"),
                                    "estimates_produced": res_result.outputs.get("estimates_produced")},
            "production_risk": {"status": risk_result.status, "target_level": "NOT_APPLICABLE",
                                "simulated_data_used": risk_result.outputs.get("simulated_data_used"),
                                "interpretation": risk_result.outputs.get("interpretation")},
            "exploration_decisions": {"status": dec_result.status,
                                      "decision_summary": dec_result.outputs.get("decision_summary", {}),
                                      "top_5": [{k: r.get(k) for k in ("rank", "target_id", "composite_score", "decision_tier")}
                                                for r in dec_result.outputs.get("top_5", [])],
                                      "safety_note": dec_result.outputs.get("safety_note")},
            "recommendations": {"status": rec_result.status,
                                "executive_summary": rec_result.outputs.get("executive_summary"),
                                "portfolio_actions": rec_result.outputs.get("portfolio_recommendations", [])},
        }

    def _overall_status(self, steps: dict) -> str:
        statuses = [v.get("status", "UNKNOWN") for v in steps.values()]
        if any(s == "FAILED" for s in statuses):
            return "PARTIAL" if any(s == "SUCCESS" for s in statuses) else "FAILED"
        return "SUCCESS"


# ---------------------------------------------------------------------------
# Report persistence
# ---------------------------------------------------------------------------
def save_report(result: dict, run_id: str) -> pathlib.Path:
    """Save the pipeline result as a JSON file in outputs/reports/."""
    filename = REPORTS_DIR / f"orchestration_report_{run_id}.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, default=str)
    logger.info("Report saved → %s", filename)
    return filename


def save_real_report(result: dict, run_id: str, directory: Optional[pathlib.Path] = None) -> pathlib.Path:
    """Save a REAL_BHARVELI pipeline result in outputs/real_bharveli/ (never mixed with simulated reports)."""
    out = pathlib.Path(directory) if directory else REAL_REPORTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    filename = out / f"real_orchestration_report_{run_id}.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, default=str)
    logger.info("Real report saved -> %s", filename)
    return filename


def print_pipeline_summary(result: dict) -> None:
    """Print a formatted pipeline summary to stdout."""
    sep = "=" * 68
    print(f"\n{sep}")
    print("  MANGANESE AI — ORCHESTRATION PIPELINE SUMMARY")
    print(sep)
    print(f"  Run ID   : {result['run_id']}")
    print(f"  Status   : {result['status']}")
    print(f"  Duration : {result.get('duration_s', 0):.2f}s")
    print(f"  Started  : {result['started_at']}")
    print()

    for step_key, step_data in result.get("pipeline_steps", {}).items():
        name     = step_data.get("agent_name", step_key)
        status   = step_data.get("status", "?")
        dur      = step_data.get("duration_s", 0)
        err_cnt  = len(step_data.get("errors", []))
        marker   = "[OK]" if status == "SUCCESS" else "[FAIL]" if status == "FAILED" else "[PART]"
        print(f"  {marker}  {name:<40}  {dur:>6.3f}s  errors={err_cnt}")

    fr = result.get("final_report", {})
    print(f"\n  {'─'*64}")
    print("  KEY RESULTS:")

    val = fr.get("data_validation", {})
    print(f"    Data Quality Score      : {val.get('quality_score', 'N/A')}%  ({val.get('total_rows','?')} rows)")

    geo = fr.get("geological_analysis", {})
    ranking = geo.get("zone_ranking", [])
    if ranking:
        top = ranking[0]
        print(f"    Top Geological Zone     : {top.get('zone')} (score {top.get('geological_score'):.1f})")

    res = fr.get("resource_assessment", {})
    print(f"    Total Contained Mn      : {res.get('total_contained_mn_Mt', 0):.4f} Mt (simulated)")
    print(f"    Economic Prospects      : {res.get('economic_prospects_count', 0)} locations")

    risk = fr.get("production_risk", {})
    print(f"    Critical Supply Risk    : {risk.get('critical_risk_count', 0)} locations")
    print(f"    Total Supply Gap        : {risk.get('total_supply_gap_kt_yr', 0):.1f} kt/yr")

    dec = fr.get("exploration_decisions", {})
    print(f"    Priority Locations      : {dec.get('tier1_count', 0)}")
    print(f"    Promising Locations     : {dec.get('tier2_count', 0)}")

    top10 = dec.get("top_10", [])
    if top10:
        print(f"\n  TOP 3 RANKED LOCATIONS:")
        for loc in top10[:3]:
            print(f"    #{loc.get('rank')}  {loc.get('location_id'):<14}  "
                  f"Zone: {loc.get('geological_zone'):<25}  "
                  f"Score: {loc.get('decision_score'):.1f}  "
                  f"[{loc.get('decision_tier')}]")

    if result.get("error"):
        print(f"\n  ERROR: {result['error']}")

    print(f"\n  Audit log entries : {len(result.get('audit_log', []))}")
    print(sep)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Stage 4 — Manganese AI Agent Orchestrator"
    )
    parser.add_argument(
        "--dataset", type=str, default=None,
        help="Path to input CSV dataset (default: data/simulated/manganese_simulated_dataset.csv)"
    )
    parser.add_argument(
        "--no-report", action="store_true",
        help="Do not save the JSON report to disk"
    )
    parser.add_argument(
        "--workers", type=int, default=3,
        help="Number of parallel workers for analysis agents (default: 3)"
    )
    args = parser.parse_args()

    orch   = ManganeseOrchestrator(
        dataset_path=args.dataset,
        max_workers=args.workers,
    )
    result = orch.run()

    print_pipeline_summary(result)

    if not args.no_report:
        report_path = save_report(result, result["run_id"])
        print(f"\n  Full JSON report: {report_path}")


if __name__ == "__main__":
    main()
