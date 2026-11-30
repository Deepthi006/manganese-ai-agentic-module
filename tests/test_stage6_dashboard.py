"""
tests/test_stage6_dashboard.py
===============================
Stage 6 — Streamlit dashboard tests.

  - service layer (dataset, validation, orchestrator + Decision Engine integration,
    saved-report handling, review persistence, downloads, Stage 2 status)
  - Plotly chart builders
  - Streamlit AppTest: app startup, every section renders, interactive flows

All writes go to pytest tmp_path (review DB via MANGANESE_REVIEW_DB; live runs
use save_reports=False). Existing outputs/ files are only read.

Run:  python -m pytest tests/test_stage6_dashboard.py -v
"""

import importlib.util
import json
import os
import pathlib
import sqlite3
import sys
import threading

import pandas as pd
import plotly.graph_objects as go
import pytest

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from dashboard.components import charts
from dashboard.services import analysis_service as asvc
from dashboard.services import data_service as dsvc
from dashboard.services import generative_status as gsvc
from dashboard.services import report_service as rsvc
from dashboard.services.review_service import (
    APPROVE, NEEDS_MORE_EVIDENCE, PENDING, REJECT, REVIEW_OPTIONS, ReviewError, ReviewStore,
)

SIM_CSV = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"
VIEWS = ["overview", "dataset", "generative", "geological", "resource", "risk",
         "control_centre", "decision", "recommendations", "human_review"]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def sim_df():
    return pd.read_csv(SIM_CSV)


@pytest.fixture(scope="module")
def bundle(sim_df):
    """One real Stage 4 + Stage 5 run (not saved to disk)."""
    calls = []
    b = asvc.run_full_analysis(sim_df, "SIMULATED", save_reports=False, progress_cb=lambda f, m: calls.append((f, m)))
    b.progress_calls = calls
    return b


@pytest.fixture(autouse=True)
def isolated_review_db(tmp_path, monkeypatch):
    monkeypatch.setenv("MANGANESE_REVIEW_DB", str(tmp_path / "reviews.db"))


def _view_script(module: str) -> str:
    return (f"import sys\nsys.path.insert(0, r'{BASE_DIR}')\n"
            f"from dashboard.views import {module}\n{module}.render()\n")


def _apptest(script: str):
    from streamlit.testing.v1 import AppTest
    return AppTest.from_string(script, default_timeout=180)


# ---------------------------------------------------------------------------
# 1. Dataset loading, upload parsing and validation
# ---------------------------------------------------------------------------
class TestDataService:
    def test_default_dataset_loads(self):
        df = dsvc.load_default_dataset()
        assert df.shape == (500, 19)

    def test_missing_default_dataset_raises(self, tmp_path):
        with pytest.raises(dsvc.DatasetLoadError):
            dsvc.load_default_dataset(tmp_path / "nope.csv")

    def test_default_labelled_simulated(self, sim_df):
        prov = dsvc.dataset_provenance(sim_df, "default")
        assert prov["label"] == "SIMULATED" and prov["is_simulated"]

    def test_uploaded_label(self, sim_df):
        prov = dsvc.dataset_provenance(sim_df.drop(columns=["data_source"]), "mine.csv")
        assert prov["label"].startswith("UPLOADED") and not prov["is_simulated"]

    def test_parse_csv_upload(self, sim_df):
        df = dsvc.parse_uploaded_file("x.csv", sim_df.head(20).to_csv(index=False).encode())
        assert df.shape == (20, 19)

    @pytest.mark.parametrize("wrap", ["records", "list", "columns"])
    def test_parse_json_upload(self, sim_df, wrap):
        head = sim_df.head(15)
        if wrap == "records":
            payload = {"records": head.to_dict(orient="records")}
        elif wrap == "list":
            payload = head.to_dict(orient="records")
        else:
            payload = head.to_dict(orient="list")
        df = dsvc.parse_uploaded_file("x.json", json.dumps(payload).encode())
        assert len(df) == 15 and "location_id" in df.columns

    @pytest.mark.parametrize("name,content", [
        ("x.csv", b""), ("x.txt", b"a,b\n1,2"), ("x.json", b"{not json"), ("x.json", b"42"),
    ])
    def test_bad_uploads_rejected(self, name, content):
        with pytest.raises(dsvc.DatasetLoadError):
            dsvc.parse_uploaded_file(name, content)

    def test_profile_counts_missing_and_duplicates(self, sim_df):
        df = pd.concat([sim_df.head(30), sim_df.head(2)], ignore_index=True)
        df.loc[10, "iron_content_pct"] = None   # row 10 is not one of the duplicated rows
        p = dsvc.profile_dataset(df)
        assert p["rows"] == 32 and p["duplicate_rows"] == 2 and p["duplicate_location_ids"] == 2
        assert p["total_missing"] == 1
        assert not p["missing_required_columns"]

    def test_validation_agent_pass(self, sim_df):
        res = dsvc.validate_dataset(sim_df)
        assert res["is_valid"] and res["status"] == "SUCCESS"
        assert res["outputs"]["quality_score"] == 100.0

    def test_validation_agent_failure_is_graceful(self, sim_df):
        res = dsvc.validate_dataset(sim_df.drop(columns=["manganese_grade_pct"]))
        assert res["status"] == "FAILED" and not res["is_valid"]
        assert "Missing required columns" in res["errors"][0]

    def test_validation_on_uploaded_csv(self, sim_df):
        bad = sim_df.head(40).copy()
        bad.loc[:5, "geological_zone"] = "Unknown_Zone"
        df = dsvc.parse_uploaded_file("u.csv", bad.to_csv(index=False).encode())
        res = dsvc.validate_dataset(df)
        assert res["is_valid"]
        assert "geological_zone" in res["outputs"]["category_violations"]

    def test_processed_dataset_joins_stage5(self, sim_df, bundle):
        out = dsvc.processed_dataset(sim_df, bundle.decision_report)
        assert len(out) == 500 and out["strategic_priority_score"].notna().all()
        assert (out["drilling_authorised"] == False).all()  # noqa: E712
        assert dsvc.to_csv_bytes(out).startswith(b"location_id")


# ---------------------------------------------------------------------------
# 2. Orchestrator + Decision Engine integration
# ---------------------------------------------------------------------------
class TestAnalysisService:
    def test_live_run_success(self, bundle):
        assert bundle.stage4_ok and bundle.pipeline_result["status"] == "SUCCESS"
        assert len(bundle.pipeline_result["pipeline_steps"]) == 6
        assert len(bundle.decision_report["ranked_targets"]) == 500
        assert not bundle.errors

    def test_progress_reported_in_order(self, bundle):
        fracs = [f for f, _ in bundle.progress_calls]
        assert fracs == sorted(fracs) and fracs[-1] == 1.0
        labels = " ".join(m for _, m in bundle.progress_calls)
        assert "Step 1/4" in labels and "Step 4/4" in labels and "Decision Engine" in labels

    def test_run_log_captured_from_orchestrator(self, bundle):
        assert any("[STEP 1/4]" in m for m in bundle.run_log)

    def test_results_match_direct_engine(self, bundle, sim_df):
        from decision_engine.engine import DecisionEngine
        direct = DecisionEngine(bundle.pipeline_result, dataframe=sim_df).run()
        assert [t["location_id"] for t in direct["ranked_targets"]] == \
               [t["location_id"] for t in bundle.decision_report["ranked_targets"]]

    def test_validation_failure_halts_and_skips_engine(self, sim_df):
        b = asvc.run_full_analysis(sim_df.drop(columns=["rock_type"]), "bad", save_reports=False)
        assert not b.stage4_ok and b.decision_report is None and b.errors

    def test_duplicate_run_blocked(self, sim_df):
        assert asvc._RUN_LOCK.acquire(blocking=False)
        try:
            assert asvc.is_running()
            with pytest.raises(asvc.AnalysisBusyError):
                asvc.run_full_analysis(sim_df, "x", save_reports=False)
        finally:
            asvc._RUN_LOCK.release()
        assert not asvc.is_running()

    def test_concurrent_runs_one_wins(self, sim_df):
        outcomes = []

        def go_run():
            try:
                asvc.run_full_analysis(sim_df.head(60), "x", save_reports=False)
                outcomes.append("ran")
            except asvc.AnalysisBusyError:
                outcomes.append("blocked")
        threads = [threading.Thread(target=go_run) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert "ran" in outcomes and len(outcomes) == 3

    def test_rerun_scenario(self, bundle):
        rep = asvc.rerun_decision_engine(bundle, "risk_averse")
        assert rep["configuration"]["scenario_name"] == "risk_averse"
        assert rep["configuration"]["supply_shortage_effect"] == "decrease"


class TestSavedReports:
    def test_no_reports_returns_none(self, tmp_path):
        assert asvc.load_saved_analysis(tmp_path / "r", tmp_path / "d") is None

    def test_missing_dataset_returns_none(self, tmp_path):
        assert asvc.load_saved_analysis(tmp_path, tmp_path, dataset_path=tmp_path / "none.csv") is None

    def _write(self, folder, name, obj):
        folder.mkdir(parents=True, exist_ok=True)
        p = folder / name
        p.write_text(json.dumps(obj, default=str), encoding="utf-8")
        return p

    def test_saved_stage4_without_decision_report(self, tmp_path, bundle):
        self._write(tmp_path / "r", "orchestration_report_RUN1.json", bundle.pipeline_result)
        b = asvc.load_saved_analysis(tmp_path / "r", tmp_path / "d")
        assert b.source == "saved reports" and b.decision_report is not None
        assert b.decision_report_paths == {}          # computed, not loaded

    def test_matching_decision_report_loaded(self, tmp_path, bundle):
        self._write(tmp_path / "r", "orchestration_report_RUN1.json", bundle.pipeline_result)
        d = self._write(tmp_path / "d", "decision_report_X_baseline.json", bundle.decision_report)
        b = asvc.load_saved_analysis(tmp_path / "r", tmp_path / "d")
        assert b.decision_report_paths["json"] == str(d)

    def test_corrupt_failed_and_test_reports_skipped(self, tmp_path, bundle):
        r = tmp_path / "r"
        good = self._write(r, "orchestration_report_GOOD.json", bundle.pipeline_result)
        os.utime(good, (1, 1))   # oldest
        self._write(r, "orchestration_report_TEST-X.json", bundle.pipeline_result)
        (r / "orchestration_report_BROKEN.json").write_text("{oops", encoding="utf-8")
        failed = dict(bundle.pipeline_result, status="FAILED")
        self._write(r, "orchestration_report_FAILED.json", failed)
        b = asvc.load_saved_analysis(r, tmp_path / "d")
        assert b.stage4_report_path == str(good)
        assert any("unreadable" in e for e in b.errors) and any("FAILED" in e for e in b.errors)

    def test_mismatched_dataset_report_skipped(self, tmp_path, bundle, sim_df):
        other = sim_df.copy()
        other["manganese_grade_pct"] += 1.0
        ds = tmp_path / "other.csv"
        other.to_csv(ds, index=False)
        self._write(tmp_path / "r", "orchestration_report_RUN1.json", bundle.pipeline_result)
        assert asvc.load_saved_analysis(tmp_path / "r", tmp_path / "d", dataset_path=ds) is None


# ---------------------------------------------------------------------------
# 3. Human review persistence
# ---------------------------------------------------------------------------
class TestReviewStore:
    def test_default_pending(self, tmp_path):
        s = ReviewStore(tmp_path / "r.db")
        assert s.status_for(["A", "B"]) == {"A": PENDING, "B": PENDING}
        assert s.history().empty

    def test_record_and_persist_across_instances(self, tmp_path):
        path = tmp_path / "r.db"
        row = ReviewStore(path).record("MN-LOC-0001", APPROVE, "Geologist A", "ok", stage4_run_id="R1")
        assert row["drilling_authorised"] is False
        again = ReviewStore(path)
        assert again.status_for(["MN-LOC-0001"])["MN-LOC-0001"] == APPROVE
        assert again.latest().iloc[0]["drilling_authorised"] == False  # noqa: E712

    def test_latest_wins_and_history_kept(self, tmp_path):
        s = ReviewStore(tmp_path / "r.db")
        s.record("L1", APPROVE, "A")
        s.record("L1", NEEDS_MORE_EVIDENCE, "B", "need assays")
        assert s.status_for(["L1"])["L1"] == NEEDS_MORE_EVIDENCE
        assert len(s.history("L1")) == 2

    @pytest.mark.parametrize("kwargs", [
        dict(location_id="L1", decision="AUTHORISE_DRILLING", reviewer="A"),
        dict(location_id="L1", decision=APPROVE, reviewer="  "),
        dict(location_id="", decision=APPROVE, reviewer="A"),
        dict(location_id="L1", decision=REJECT, reviewer="A", comment=""),
        dict(location_id="L1", decision=NEEDS_MORE_EVIDENCE, reviewer="A"),
    ])
    def test_invalid_submissions_rejected(self, tmp_path, kwargs):
        s = ReviewStore(tmp_path / "r.db")
        with pytest.raises(ReviewError):
            s.record(**kwargs)
        assert s.history().empty

    def test_database_blocks_drilling_authorisation(self, tmp_path):
        s = ReviewStore(tmp_path / "r.db")
        with sqlite3.connect(s.path) as con, pytest.raises(sqlite3.IntegrityError):
            con.execute("INSERT INTO review_decisions (location_id, decision, reviewer, drilling_authorised, recorded_at) "
                        "VALUES ('L1', 'APPROVE', 'x', 1, 'now')")

    def test_summary_counts(self, tmp_path):
        s = ReviewStore(tmp_path / "r.db")
        s.record("L1", APPROVE, "A")
        s.record("L2", REJECT, "A", "low grade")
        counts = s.summary(["L1", "L2", "L3"])
        assert counts == {PENDING: 1, APPROVE: 1, NEEDS_MORE_EVIDENCE: 0, REJECT: 1}
        assert set(counts) == set(REVIEW_OPTIONS)


# ---------------------------------------------------------------------------
# 4. Report views and downloads
# ---------------------------------------------------------------------------
class TestReportService:
    def test_agent_status_table(self, bundle):
        t = rsvc.agent_status_table(bundle.pipeline_result)
        assert len(t) == 6 and (t["status"] == "SUCCESS").all()

    def test_agent_status_after_halt(self, sim_df):
        b = asvc.run_full_analysis(sim_df.head(5), "tiny", save_reports=False)
        t = rsvc.agent_status_table(b.pipeline_result).set_index("step")
        assert t.loc["step1_validation", "status"] == "NOT_RUN" or t.loc["step1_validation", "status"] == "FAILED"
        assert t.loc["step4_recommendation", "status"] == "NOT_RUN"

    def test_agent_status_none(self):
        assert (rsvc.agent_status_table(None)["status"] == "NOT_RUN").all()

    def test_audit_log(self, bundle):
        a = rsvc.audit_log_frame(bundle.pipeline_result)
        assert len(a) == 6 and a.iloc[0]["agent_name"] == "Data Validation Agent"
        assert rsvc.audit_log_frame({}).empty

    def test_ranked_frame_and_csv(self, bundle):
        f = rsvc.ranked_frame(bundle.decision_report)
        assert len(f) == 500 and f["uncertainty_class"].notna().all()
        csv = pd.read_csv(pd.io.common.BytesIO(rsvc.ranked_targets_csv(bundle.decision_report)))
        assert len(csv) == 500 and (csv["drilling_authorised"] == False).all()  # noqa: E712

    def test_json_downloads_roundtrip(self, bundle):
        for obj in (bundle.pipeline_result, bundle.decision_report):
            assert json.loads(rsvc.json_bytes(obj))["report_metadata" if "ranked_targets" in obj else "run_id"]

    def test_summary_markdown(self, bundle):
        md = rsvc.summary_markdown(bundle, {PENDING: 500})
        top = bundle.decision_report["ranked_targets"][0]["location_id"]
        assert top in md and "Drilling is NOT authorised" in md and "EXPERIMENTAL" in md

    def test_explanation_for_any_target(self, bundle):
        last = bundle.decision_report["ranked_targets"][-1]["location_id"]
        card = rsvc.explanation_for(bundle.decision_report, last)
        assert card["drilling_authorised"] is False and last in card["explanation"]
        assert rsvc.explanation_for(bundle.decision_report, "NOPE") is None

    def test_missing_evidence_and_warnings(self, bundle):
        assert rsvc.missing_evidence_frame(bundle.decision_report).empty   # clean simulated data
        w = rsvc.warnings_list(bundle)
        assert all({"source", "severity", "message"} <= set(x) for x in w)

    def test_empty_inputs_graceful(self):
        assert rsvc.ranked_frame(None).empty and rsvc.uncertainty_frame(None).empty
        assert rsvc.missing_evidence_frame(None).empty


# ---------------------------------------------------------------------------
# 5. Stage 2 status (truthful: verified only when every acceptance criterion passes)
# ---------------------------------------------------------------------------
class TestGenerativeStatus:
    def test_status_consistent_with_acceptance_checks(self):
        s = gsvc.stage2_status()
        if s["is_complete"]:
            assert s["status"] == gsvc.VERIFIED
            assert s["checks"] and all(c["passed"] for c in s["checks"])
            assert "not a validation against real geological data" in s["scope"]
        else:
            assert s["status"] in (gsvc.PENDING_VERIFICATION, gsvc.OUTPUT_PRESENT_UNVERIFIED, gsvc.CRITERIA_NOT_MET)

    def test_saved_zone_hierarchical_output_is_verified(self):
        if not gsvc.EXPECTED_OUTPUTS["synthetic_csv"].exists():
            pytest.skip("No synthetic output present.")
        s = gsvc.stage2_status()
        assert s["strategy"] == "zone_hierarchical" and s["status"] == gsvc.VERIFIED and len(s["checks"]) == 17

    def test_failing_criterion_is_never_verified(self):
        report = gsvc.load_quality_report()
        if not report or not report.get("zone_statistics"):
            pytest.skip("No quality report present.")
        bad = json.loads(json.dumps(report))
        bad["zone_statistics"]["boundary_mass_pct"] = 2.5
        failed = [c["criterion"] for c in gsvc.acceptance_checks(bad) if not c["passed"]]
        assert failed == ["Boundary mass"]

    def test_missing_statistics_give_no_checks(self):
        assert gsvc.acceptance_checks({}) == []
        assert gsvc.acceptance_checks({"zone_statistics": {"available": False}}) == []

    def test_dependency_detection_matches_environment(self):
        deps = gsvc.dependency_status()
        assert deps["sdv"] == (importlib.util.find_spec("sdv") is not None)

    def test_modules_inspected_without_import(self):
        s = gsvc.stage2_status()
        names = {f["name"] for m in s["modules"] for f in m["functions"]}
        assert "generate_synthetic_dataset" in names and "run_full_evaluation" in names

    @pytest.mark.skipif(importlib.util.find_spec("sdv") is not None, reason="SDV installed")
    def test_generator_refuses_without_sdv(self):
        with pytest.raises(RuntimeError):
            gsvc.run_generator(10)


# ---------------------------------------------------------------------------
# 6. Chart builders
# ---------------------------------------------------------------------------
class TestCharts:
    def test_location_map(self, sim_df):
        fig = charts.location_map(sim_df, color="geological_zone", size="estimated_tonnage_Mt")
        assert isinstance(fig, go.Figure) and fig.data and fig.data[0].type == "scattergeo"
        assert sum(len(t.lat) for t in fig.data) == 500

    def test_map_without_coordinates(self, sim_df):
        fig = charts.location_map(sim_df.drop(columns=["latitude"]))
        assert not fig.data and fig.layout.annotations

    def test_core_builders(self, sim_df, bundle):
        dr = bundle.decision_report
        ranked = rsvc.ranked_frame(dr)
        figs = [
            charts.histogram(sim_df, "prospectivity_score", color="geological_zone", vline=65),
            charts.bar(ranked.head(5), "location_id", "strategic_priority_score"),
            charts.donut(dr["summary"]["tier_counts"]),
            charts.scatter(sim_df, "expected_demand_kt_yr", "predicted_production_kt_yr", diagonal=True),
            charts.box(sim_df, "geological_zone", "manganese_grade_pct"),
            charts.score_breakdown(ranked, 10),
            charts.criterion_waterfall(dr["ranked_targets"][0]["score_breakdown"]),
            charts.sensitivity_chart(dr["sensitivity_analysis"]["weights"]["runs"]),
            charts.grouped_metric_bars(dr["production_risk_report"]["by_zone"],
                                       {"total_production_kt_yr": "P", "total_demand_kt_yr": "D"}),
            charts.stacked_counts(dr["production_risk_report"]["by_zone"], "risk_level_counts",
                                  ["CRITICAL", "HIGH", "MEDIUM", "LOW"], {}),
        ]
        for fig in figs:
            assert isinstance(fig, go.Figure) and len(fig.data) > 0

    def test_waterfall_total_equals_score(self, bundle):
        t = bundle.decision_report["ranked_targets"][0]
        fig = charts.criterion_waterfall(t["score_breakdown"])
        assert abs(fig.data[0].y[-1] - t["strategic_priority_score"]) < 0.01

    def test_range_bars_errors(self, bundle):
        cats = pd.DataFrame(bundle.decision_report["resource_uncertainty"]["by_resource_category"]).T.reset_index()
        fig = charts.range_bars(cats, "index", "contained_mn_low_Mt", "contained_mn_Mt", "contained_mn_high_Mt")
        assert (fig.data[0].error_y.array >= 0).all() and (fig.data[0].error_y.arrayminus >= 0).all()

    def test_empty_inputs_return_placeholder(self):
        for fig in (charts.histogram(pd.DataFrame(), "x"), charts.donut({}), charts.score_breakdown(pd.DataFrame()),
                    charts.sensitivity_chart([]), charts.grouped_metric_bars({}, {})):
            assert isinstance(fig, go.Figure) and not fig.data


# ---------------------------------------------------------------------------
# 7. Streamlit AppTest — startup, navigation sections, interactions
# ---------------------------------------------------------------------------
class TestStreamlitApp:
    def test_app_starts(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(BASE_DIR / "app.py"), default_timeout=180).run()
        assert not at.exception
        sidebar_text = " ".join(m.value for m in at.sidebar.markdown)
        assert "MANGANESE EXPLORATION INTELLIGENCE SYSTEM" in sidebar_text
        assert gsvc.stage2_status()["status"] in sidebar_text
        assert any(m.label == "Exploration locations" for m in at.metric)

    @pytest.mark.parametrize("view", VIEWS)
    def test_every_section_renders(self, view):
        at = _apptest(_view_script(view)).run()
        assert not at.exception, [e.value for e in at.exception]

    @pytest.mark.parametrize("view", ["overview", "geological", "resource", "risk", "decision",
                                      "recommendations", "human_review"])
    def test_sections_handle_missing_reports(self, view):
        at = _apptest(_view_script(view))
        at.session_state["mx_bundle"] = None
        at.run()
        assert not at.exception
        assert any("No successful analysis" in i.value for i in at.info)

    def test_generative_section_status_is_truthful(self):
        at = _apptest(_view_script("generative")).run()
        assert not at.exception
        s = gsvc.stage2_status()
        badges = " ".join(m.value for m in at.markdown if "mx-badge" in m.value)
        assert s["status"] in badges
        if s["is_complete"]:
            assert any("verified against the simulated seed" in x.value for x in at.success)
            assert any("not a validation against real geological data" in x.value for x in at.info)
        else:
            assert "NOT VERIFIED" in badges and any("not verified" in w.value for w in at.warning)

    def test_dataset_validation_button(self):
        at = _apptest(_view_script("dataset")).run()
        btn = next(b for b in at.button if b.label == "Validate dataset")
        btn.click().run()
        assert not at.exception
        assert any("Validation PASSED" in s.value for s in at.success)

    def test_control_centre_run_analysis(self):
        before = {p.name: p.stat().st_mtime for p in (BASE_DIR / "outputs" / "reports").glob("*.json")}
        at = _apptest(_view_script("control_centre")).run()
        at.checkbox(key="cc_save").uncheck().run()
        at.button(key="cc_run").click().run()
        assert not at.exception, [e.value for e in at.exception]
        bundle = at.session_state["mx_bundle"]
        assert bundle.source == "live run" and bundle.stage4_ok and bundle.decision_report
        assert bundle.stage4_report_path is None
        after = {p.name: p.stat().st_mtime for p in (BASE_DIR / "outputs" / "reports").glob("*.json")}
        assert before == after          # nothing written when saving is off
        assert not asvc.is_running()

    def test_human_review_requires_explicit_decision(self):
        at = _apptest(_view_script("human_review")).run()
        at.text_input[0].input("Reviewer One")
        at.button[0].click().run()                 # submit with no decision selected
        assert any("Select a decision" in e.value for e in at.error)
        assert ReviewStore().history().empty

    def test_human_review_records_and_persists(self):
        at = _apptest(_view_script("human_review")).run()
        loc = at.selectbox(key="hr_loc").value
        at.text_input[0].input("Reviewer One")
        at.radio[0].set_value(APPROVE)
        at.text_area[0].input("Strong breakdown; plan mapping.")
        at.button[0].click().run()
        assert not at.exception
        hist = ReviewStore().history(loc)
        assert len(hist) == 1 and hist.iloc[0]["decision"] == APPROVE
        assert hist.iloc[0]["drilling_authorised"] == False  # noqa: E712
        # a fresh session (dashboard rerun) still sees the decision
        at2 = _apptest(_view_script("human_review")).run()
        assert any(APPROVE in m.value for m in at2.markdown)
