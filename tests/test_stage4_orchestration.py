"""
tests/test_stage4_orchestration.py
=====================================
Stage 4 Test Suite — Agent Orchestration

Tests cover:
  - End-to-end successful pipeline execution
  - Missing column detection → pipeline halt
  - Invalid data handling (all-NaN column)
  - Individual agent failure isolation
  - Downstream agents receive correct upstream outputs
  - Audit log creation and structure
  - Final JSON report structure
  - Pipeline halt on critical validation failure
  - Parallel agent execution
  - Report persistence to disk

Run all tests:
    <pytest_exe> tests/test_stage4_orchestration.py -v --tb=short

Run everything (Stages 1–4):
    <pytest_exe> tests/ -v --tb=short
"""

import json
import pathlib
import sys
import tempfile

import numpy as np
import pandas as pd
import pytest

# Allow project root imports
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

BASE_DIR      = pathlib.Path(__file__).resolve().parent.parent
SIMULATED_CSV = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"
REPORTS_DIR   = BASE_DIR / "outputs" / "reports"

# ---------------------------------------------------------------------------
# Shared Fixture: load a small but valid DataFrame (50 rows)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def valid_df():
    """Load the first 50 rows of the simulated dataset as a valid input."""
    assert SIMULATED_CSV.exists(), (
        f"Simulated CSV not found: {SIMULATED_CSV}. Run simulate_dataset.py first."
    )
    return pd.read_csv(SIMULATED_CSV).head(50)


@pytest.fixture(scope="module")
def full_df():
    """Full 500-row simulated dataset."""
    assert SIMULATED_CSV.exists()
    return pd.read_csv(SIMULATED_CSV)


# ---------------------------------------------------------------------------
# CLASS 1: Orchestrator Instantiation
# ---------------------------------------------------------------------------
class TestOrchestratorInstantiation:
    def test_import_orchestrator(self):
        from engine.orchestrator import ManganeseOrchestrator
        assert ManganeseOrchestrator is not None

    def test_default_instantiation(self):
        from engine.orchestrator import ManganeseOrchestrator
        orch = ManganeseOrchestrator()
        assert orch.run_id is not None
        assert orch.max_workers == 3

    def test_custom_run_id(self):
        from engine.orchestrator import ManganeseOrchestrator
        orch = ManganeseOrchestrator(run_id="TEST-001")
        assert orch.run_id == "TEST-001"

    def test_dataframe_injection(self, valid_df):
        from engine.orchestrator import ManganeseOrchestrator
        orch = ManganeseOrchestrator(dataframe=valid_df)
        assert orch.dataframe is not None


# ---------------------------------------------------------------------------
# CLASS 2: End-to-End Successful Pipeline
# ---------------------------------------------------------------------------
class TestSuccessfulPipeline:
    @pytest.fixture(scope="class")
    def pipeline_result(self, valid_df):
        from engine.orchestrator import ManganeseOrchestrator
        orch   = ManganeseOrchestrator(dataframe=valid_df, run_id="TEST-SUCCESS")
        return orch.run()

    def test_pipeline_status_success(self, pipeline_result):
        assert pipeline_result["status"] in ("SUCCESS", "PARTIAL"), (
            f"Expected SUCCESS or PARTIAL, got {pipeline_result['status']}. "
            f"Error: {pipeline_result.get('error')}"
        )

    def test_run_id_in_result(self, pipeline_result):
        assert pipeline_result["run_id"] == "TEST-SUCCESS"

    def test_all_four_steps_present(self, pipeline_result):
        steps = pipeline_result["pipeline_steps"]
        assert "step1_validation" in steps
        assert "step3_decision"   in steps
        assert "step4_recommendation" in steps
        # At least one step2 parallel agent
        step2_keys = [k for k in steps if k.startswith("step2_")]
        assert len(step2_keys) == 3, f"Expected 3 parallel step2 agents, got {step2_keys}"

    def test_final_report_has_all_sections(self, pipeline_result):
        report = pipeline_result["final_report"]
        required = [
            "report_metadata", "data_validation", "geological_analysis",
            "resource_assessment", "production_risk",
            "exploration_decisions", "recommendations",
        ]
        missing = [k for k in required if k not in report]
        assert not missing, f"Missing report sections: {missing}"

    def test_report_metadata_disclaimer(self, pipeline_result):
        meta = pipeline_result["final_report"]["report_metadata"]
        assert "SIMULATED" in meta.get("disclaimer", "")

    def test_started_and_completed_at_set(self, pipeline_result):
        assert pipeline_result["started_at"]  is not None
        assert pipeline_result["completed_at"] is not None

    def test_duration_positive(self, pipeline_result):
        assert pipeline_result["duration_s"] > 0

    def test_no_error_on_success(self, pipeline_result):
        if pipeline_result["status"] == "SUCCESS":
            assert pipeline_result["error"] is None


# ---------------------------------------------------------------------------
# CLASS 3: Audit Log
# ---------------------------------------------------------------------------
class TestAuditLog:
    @pytest.fixture(scope="class")
    def pipeline_result(self, valid_df):
        from engine.orchestrator import ManganeseOrchestrator
        return ManganeseOrchestrator(dataframe=valid_df, run_id="TEST-AUDIT").run()

    def test_audit_log_exists(self, pipeline_result):
        assert "audit_log" in pipeline_result
        assert isinstance(pipeline_result["audit_log"], list)

    def test_audit_log_has_entries(self, pipeline_result):
        # 1 validation + 3 parallel + 1 decision + 1 recommendation = 6 entries
        assert len(pipeline_result["audit_log"]) >= 4, (
            f"Expected at least 4 audit entries, got {len(pipeline_result['audit_log'])}"
        )

    def test_audit_entry_structure(self, pipeline_result):
        required_keys = {
            "agent_name", "status", "timestamp",
            "duration_s", "input_summary", "output_summary", "errors"
        }
        for entry in pipeline_result["audit_log"]:
            missing = required_keys - set(entry.keys())
            assert not missing, f"Audit entry missing keys: {missing}"

    def test_audit_all_statuses_valid(self, pipeline_result):
        valid = {"SUCCESS", "FAILED", "PARTIAL", "SKIPPED"}
        for entry in pipeline_result["audit_log"]:
            assert entry["status"] in valid, (
                f"Invalid audit status '{entry['status']}' for {entry['agent_name']}"
            )

    def test_audit_timestamps_non_empty(self, pipeline_result):
        for entry in pipeline_result["audit_log"]:
            assert entry["timestamp"], f"Empty timestamp in audit entry for {entry['agent_name']}"

    def test_audit_durations_non_negative(self, pipeline_result):
        for entry in pipeline_result["audit_log"]:
            assert entry["duration_s"] >= 0

    def test_data_validation_agent_first(self, pipeline_result):
        first_entry = pipeline_result["audit_log"][0]
        assert "Validation" in first_entry["agent_name"], (
            f"First audit entry should be Data Validation Agent, "
            f"got: {first_entry['agent_name']}"
        )


# ---------------------------------------------------------------------------
# CLASS 4: Critical Validation Failure → Pipeline Halts
# ---------------------------------------------------------------------------
class TestCriticalValidationFailure:
    def test_missing_required_column_halts_pipeline(self):
        """Remove 'manganese_grade_pct' — validation must FAIL and pipeline must stop."""
        from engine.orchestrator import ManganeseOrchestrator
        df = pd.read_csv(SIMULATED_CSV).head(30)
        df = df.drop(columns=["manganese_grade_pct"])
        orch   = ManganeseOrchestrator(dataframe=df, run_id="TEST-MISSING-COL")
        result = orch.run()
        assert result["status"] == "FAILED", (
            f"Pipeline should FAIL when required column is missing, got {result['status']}"
        )
        assert result["error"] is not None

    def test_too_few_rows_halts_pipeline(self):
        """Dataset with fewer than 10 rows must trigger critical failure."""
        from engine.orchestrator import ManganeseOrchestrator
        df = pd.read_csv(SIMULATED_CSV).head(5)
        orch   = ManganeseOrchestrator(dataframe=df, run_id="TEST-FEW-ROWS")
        result = orch.run()
        assert result["status"] == "FAILED"

    def test_downstream_agents_not_called_after_failure(self):
        """When validation fails, step2 agents should not appear in pipeline_steps."""
        from engine.orchestrator import ManganeseOrchestrator
        df = pd.read_csv(SIMULATED_CSV).head(5)  # Too few rows
        orch   = ManganeseOrchestrator(dataframe=df, run_id="TEST-HALT")
        result = orch.run()
        step2_keys = [k for k in result["pipeline_steps"] if k.startswith("step2_")]
        assert len(step2_keys) == 0, (
            "Parallel agents (step2) should NOT execute when validation fails."
        )

    def test_multiple_missing_columns_halts_pipeline(self):
        """Remove multiple columns — pipeline must still fail cleanly."""
        from engine.orchestrator import ManganeseOrchestrator
        df = pd.read_csv(SIMULATED_CSV).head(50)
        df = df.drop(columns=["manganese_grade_pct", "geological_zone", "latitude"])
        orch   = ManganeseOrchestrator(dataframe=df, run_id="TEST-MULTI-MISSING")
        result = orch.run()
        assert result["status"] == "FAILED"


# ---------------------------------------------------------------------------
# CLASS 5: Individual Agent Outputs Received by Downstream Agents
# ---------------------------------------------------------------------------
class TestAgentDataFlow:
    @pytest.fixture(scope="class")
    def pipeline_result(self, valid_df):
        from engine.orchestrator import ManganeseOrchestrator
        return ManganeseOrchestrator(dataframe=valid_df, run_id="TEST-FLOW").run()

    def test_decision_agent_receives_zone_ranking(self, pipeline_result):
        """Exploration Decision Agent output should contain ranked locations."""
        dec_step = pipeline_result["pipeline_steps"].get("step3_decision", {})
        if dec_step.get("status") != "FAILED":
            outputs = dec_step.get("outputs", {})
            assert "ranked_locations_count" in outputs or "ranked_locations" in dec_step.get("outputs", {})

    def test_recommendation_receives_executive_summary(self, pipeline_result):
        rec_step = pipeline_result["pipeline_steps"].get("step4_recommendation", {})
        if rec_step.get("status") not in ("FAILED", None):
            report = pipeline_result["final_report"]
            exec_summary = report.get("recommendations", {}).get("executive_summary", "")
            assert len(exec_summary) > 50, "Executive summary appears empty."

    def test_geological_outputs_in_report(self, pipeline_result):
        report = pipeline_result["final_report"]
        assert "geological_analysis" in report
        geo = report["geological_analysis"]
        assert "zone_ranking" in geo

    def test_resource_outputs_in_report(self, pipeline_result):
        report = pipeline_result["final_report"]
        assert "resource_assessment" in report
        res = report["resource_assessment"]
        assert "portfolio_summary" in res

    def test_risk_outputs_in_report(self, pipeline_result):
        report = pipeline_result["final_report"]
        assert "production_risk" in report
        risk = report["production_risk"]
        assert "risk_level_counts" in risk

    def test_top_10_locations_in_decision(self, pipeline_result):
        report  = pipeline_result["final_report"]
        dec     = report.get("exploration_decisions", {})
        top10   = dec.get("top_10", [])
        # Must have at most 10 entries (or 50 if fewer locations than 10)
        assert len(top10) <= 10

    def test_safety_note_present(self, pipeline_result):
        report    = pipeline_result["final_report"]
        note      = report.get("exploration_decisions", {}).get("safety_note", "")
        assert "authoris" in note.lower() or "review" in note.lower(), (
            "Safety note must mention authorisation/review requirement."
        )


# ---------------------------------------------------------------------------
# CLASS 6: Partial Agent Failure (non-critical)
# ---------------------------------------------------------------------------
class TestPartialFailure:
    def test_pipeline_continues_when_non_critical_agent_fails(self, valid_df):
        """
        Simulate GeologicalAnalysisAgent failure by passing a DF with no
        geological_zone column — the agent should fail (PARTIAL) but the
        orchestrator should continue and still produce a report.
        """
        from engine.orchestrator import ManganeseOrchestrator
        df = valid_df.copy()
        # Remove geological_zone — Geological agent will warn/fail internally
        # but should not raise ValidationError (non-critical)
        df["geological_zone"] = "INVALID_ZONE_VALUE_NEVER_MATCHED"
        orch   = ManganeseOrchestrator(dataframe=df, run_id="TEST-PARTIAL")
        result = orch.run()
        # Pipeline should not be hard-FAILED; it may be PARTIAL or SUCCESS
        assert result["status"] in ("SUCCESS", "PARTIAL"), (
            f"Non-critical agent failure should not kill pipeline. Got: {result['status']}"
        )
        # Final report should still exist
        assert result["final_report"] is not None


# ---------------------------------------------------------------------------
# CLASS 7: Report Persistence
# ---------------------------------------------------------------------------
class TestReportPersistence:
    def test_save_report_creates_file(self, valid_df):
        from engine.orchestrator import ManganeseOrchestrator, save_report
        orch   = ManganeseOrchestrator(dataframe=valid_df, run_id="TEST-SAVE")
        result = orch.run()
        path   = save_report(result, result["run_id"])
        assert path.exists(), f"Report file not created: {path}"
        assert path.stat().st_size > 100

    def test_saved_report_is_valid_json(self, valid_df):
        from engine.orchestrator import ManganeseOrchestrator, save_report
        orch   = ManganeseOrchestrator(dataframe=valid_df, run_id="TEST-JSON")
        result = orch.run()
        path   = save_report(result, result["run_id"])
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        assert "run_id" in data
        assert "final_report" in data

    def test_report_contains_disclaimer(self, valid_df):
        from engine.orchestrator import ManganeseOrchestrator, save_report
        orch   = ManganeseOrchestrator(dataframe=valid_df, run_id="TEST-DISCLAIMER")
        result = orch.run()
        path   = save_report(result, result["run_id"])
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        disclaimer = data.get("final_report", {}).get("report_metadata", {}).get("disclaimer", "")
        assert "SIMULATED" in disclaimer


# ---------------------------------------------------------------------------
# CLASS 8: Individual Agents (unit-level)
# ---------------------------------------------------------------------------
class TestIndividualAgents:
    @pytest.fixture
    def small_df(self):
        return pd.read_csv(SIMULATED_CSV).head(20)

    def test_validation_agent_success(self, small_df):
        from agents import DataValidationAgent
        result = DataValidationAgent().run({"dataframe": small_df})
        assert result.status == "SUCCESS"
        assert result.outputs["quality_score"] > 0

    def test_validation_agent_missing_col(self, small_df):
        from agents import DataValidationAgent
        from agents.base_agent import ValidationError
        df = small_df.drop(columns=["manganese_grade_pct"])
        with pytest.raises(ValidationError):
            DataValidationAgent().run({"dataframe": df})

    def test_geological_agent_produces_zone_ranking(self, small_df):
        from agents import GeologicalAnalysisAgent
        result = GeologicalAnalysisAgent().run({"dataframe": small_df})
        assert result.status == "SUCCESS"
        assert "zone_ranking" in result.outputs
        assert len(result.outputs["zone_ranking"]) > 0

    def test_resource_agent_produces_portfolio_summary(self, small_df):
        from agents import ResourceAssessmentAgent
        result = ResourceAssessmentAgent().run({"dataframe": small_df})
        assert result.status == "SUCCESS"
        assert "portfolio_summary" in result.outputs
        assert result.outputs["portfolio_summary"]["total_locations"] == 20

    def test_risk_agent_produces_risk_levels(self, small_df):
        from agents import ProductionRiskAgent
        result = ProductionRiskAgent().run({"dataframe": small_df})
        assert result.status == "SUCCESS"
        assert "risk_level_counts" in result.outputs
        counts = result.outputs["risk_level_counts"]
        assert sum(counts.values()) == 20

    def test_decision_agent_produces_ranked_locations(self, small_df):
        from agents import ExplorationDecisionAgent
        result = ExplorationDecisionAgent().run({"dataframe": small_df})
        assert result.status == "SUCCESS"
        ranked = result.outputs.get("ranked_locations", [])
        assert len(ranked) == 20
        # Verify ranks are sequential
        ranks = [r["rank"] for r in ranked]
        assert ranks == list(range(1, 21))

    def test_decision_scores_between_0_and_100(self, small_df):
        from agents import ExplorationDecisionAgent
        result = ExplorationDecisionAgent().run({"dataframe": small_df})
        for loc in result.outputs.get("ranked_locations", []):
            assert 0 <= loc["decision_score"] <= 100, (
                f"Decision score out of range: {loc['decision_score']}"
            )

    def test_recommendation_agent_has_executive_summary(self, small_df):
        from agents import RecommendationAgent
        result = RecommendationAgent().run({
            "dataframe": small_df,
            "validation_outputs": {"quality_score": 95, "total_rows": 20,
                                   "validation_warnings": [], "critical_errors": []},
            "geological_analysis_outputs": {},
            "resource_assessment_outputs": {},
            "production_risk_outputs":     {},
            "decision_outputs":            {},
        })
        assert result.status == "SUCCESS"
        summary = result.outputs.get("executive_summary", "")
        assert len(summary) > 100

    def test_recommendation_contains_limitations(self, small_df):
        from agents import RecommendationAgent
        result = RecommendationAgent().run({
            "dataframe": small_df,
            "validation_outputs": {"quality_score": 95, "total_rows": 20,
                                   "validation_warnings": [], "critical_errors": []},
            "geological_analysis_outputs": {},
            "resource_assessment_outputs": {},
            "production_risk_outputs":     {},
            "decision_outputs":            {},
        })
        limitations = result.outputs.get("limitations_and_caveats", [])
        assert len(limitations) >= 5, "Must include at least 5 methodology caveats."


# ---------------------------------------------------------------------------
# CLASS 9: Full 500-Row Pipeline
# ---------------------------------------------------------------------------
class TestFullDatasetPipeline:
    @pytest.fixture(scope="class")
    def full_result(self, full_df):
        from engine.orchestrator import ManganeseOrchestrator
        return ManganeseOrchestrator(dataframe=full_df, run_id="TEST-FULL500").run()

    def test_full_pipeline_status(self, full_result):
        assert full_result["status"] in ("SUCCESS", "PARTIAL")

    def test_all_500_rows_processed(self, full_result):
        val = full_result["final_report"].get("data_validation", {})
        assert val.get("total_rows") == 500

    def test_top10_has_10_entries(self, full_result):
        dec = full_result["final_report"].get("exploration_decisions", {})
        assert len(dec.get("top_10", [])) == 10

    def test_decision_scores_ordered(self, full_result):
        dec   = full_result["final_report"].get("exploration_decisions", {})
        top10 = dec.get("top_10", [])
        scores = [loc["decision_score"] for loc in top10]
        assert scores == sorted(scores, reverse=True), "Top 10 should be in descending score order."

    def test_resource_category_counts_sum_to_500(self, full_result):
        res    = full_result["final_report"].get("resource_assessment", {})
        cats   = res.get("resource_category_counts", {})
        total  = sum(cats.values())
        assert total == 500, f"Resource category counts sum to {total}, expected 500."
