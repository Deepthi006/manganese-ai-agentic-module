"""
tests/test_real_integration.py
===============================
REAL_BHARVELI integration: adapter, six-agent real-mode contracts, orchestration (both modes),
retries and dependencies, real-mode Decision Engine, provenance, human review, synthetic
validation report, new dashboard pages, and backward compatibility of the simulated path.
"""

import copy
import hashlib
import json
import pathlib
import sys

import pandas as pd
import pytest

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from agents import (DataValidationAgent, ExplorationDecisionAgent, GeologicalAnalysisAgent,  # noqa: E402
                    ProductionRiskAgent, RecommendationAgent, ResourceAssessmentAgent)
from agents.base_agent import AgentError, BaseAgent, ValidationError  # noqa: E402
from agents.modes import REAL_BHARVELI, SIMULATED, SYNTHETIC, get_mode, mode_from_dataframe  # noqa: E402
from decision_engine import real_mode as rm  # noqa: E402
from engine.orchestrator import ManganeseOrchestrator, save_real_report  # noqa: E402
from integration import bharveli_adapter as ad  # noqa: E402

TEAM = BASE_DIR / "incoming_team_data"
GEOJSON = TEAM / ad.TARGETS_REL
SIM_CSV = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"
SYN_CSV = BASE_DIR / "data" / "synthetic" / "manganese_synthetic_dataset.csv"
pytestmark = pytest.mark.skipif(not GEOJSON.exists(), reason="incoming_team_data not present")


def _sha_tree(root: pathlib.Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix in (".geojson", ".json", ".csv"):
            h.update(p.as_posix().encode()); h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def ds():
    return ad.load_bharveli()


@pytest.fixture(scope="module")
def real_run():
    return ManganeseOrchestrator(mode=REAL_BHARVELI, run_id="TEST-REAL").run()


@pytest.fixture(scope="module")
def real_de(real_run):
    return rm.RealDecisionEngine(real_run).run()


@pytest.fixture(autouse=True)
def isolated_review_db(tmp_path, monkeypatch):
    monkeypatch.setenv("MANGANESE_REVIEW_DB", str(tmp_path / "reviews.db"))


def _write_fc(tmp_path, features):
    p = tmp_path / ad.TARGETS_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    return tmp_path


def _feat(tid="T1", score=0.9, ring=None, **props):
    ring = ring or [[80.2, 21.85], [80.201, 21.85], [80.201, 21.851], [80.2, 21.851], [80.2, 21.85]]
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"target_id": tid, "score": score, **props}}


# ---------------------------------------------------------------------------
class TestModes:
    def test_default_mode_is_simulated(self):
        assert get_mode({}) == SIMULATED and get_mode({"data_mode": "real_bharveli"}) == REAL_BHARVELI

    def test_unknown_mode_rejected(self):
        with pytest.raises(ValueError):
            get_mode({"data_mode": "MIXED"})

    def test_mode_from_dataframe(self):
        assert mode_from_dataframe(pd.read_csv(SIM_CSV)) == SIMULATED
        assert mode_from_dataframe(pd.read_csv(SYN_CSV)) == SYNTHETIC
        assert mode_from_dataframe(pd.DataFrame({"a": [1]})) == SIMULATED


# ---------------------------------------------------------------------------
class TestAdapter:
    def test_loads_all_15_real_targets_cleanly(self, ds):
        assert len(ds.targets) == 15 and ds.excluded == [] and ds.issue_counts() == {"ERROR": 0, "WARNING": 0}

    def test_provenance(self, ds):
        p = ds.provenance
        assert p["source_sha256"] == hashlib.sha256(GEOJSON.read_bytes()).hexdigest()
        assert p["data_mode"] == REAL_BHARVELI and p["read_only"] is True
        assert p["model_version"] == "d2-pu-ensemble-v2-no-abs-elevation" and p["n_features_in_source"] == 15
        assert all(t["source_reference"]["file"].endswith("prospectivity_targets.geojson") for t in ds.targets)

    def test_tgt001_values_preserved(self, ds):
        t = next(x for x in ds.targets if x["target_id"] == "TGT_001")
        assert (t["score"], t["area_ha"], t["uncertainty"]) == (0.942034900188446, 7.0, 0.03626915067434311)
        assert t["dist_to_known_working_m"] == 250.59928172283335
        assert t["surface_analogue_score"] == 0.9499775368274084 and t["geologic_setting_score"] == 0.9340923514037694
        assert len(t["shap_drivers"]) == 8

    def test_polygon_area_independently_consistent(self, ds):
        assert all(t["area_consistency_rel_diff"] < 0.01 for t in ds.targets)

    def test_inside_manifest_bbox(self, ds):
        b = ds.context["study_area_bbox_wgs84"]
        assert all(b[0] <= t["centroid_lon"] <= b[2] and b[1] <= t["centroid_lat"] <= b[3] for t in ds.targets)

    def test_agent_input_contract(self, ds):
        i = ds.to_agent_inputs("R1")
        assert i["data_mode"] == REAL_BHARVELI and len(i["real_targets"]) == 15 and "dataframe" not in i
        assert "manganese_grade_pct" in i["unavailable_evidence"]

    def test_duplicate_ids_excluded(self, tmp_path):
        d = ad.load_bharveli(_write_fc(tmp_path, [_feat("A"), _feat("A"), _feat("B")]))
        assert [t["target_id"] for t in d.targets] == ["A", "B"]
        assert any("duplicate" in i["message"] for i in d.issues)

    @pytest.mark.parametrize("bad", [
        _feat("X", score=1.5), _feat("X", score="high"), _feat(None),
        _feat("X", ring=[[80.2, 21.85], [80.21, 21.85], [80.21, 21.86]]),                       # < 4 points
        _feat("X", ring=[[80.2, 21.85], [80.21, 21.85], [80.21, 21.86], [80.2, 21.86]]),        # not closed
        _feat("X", ring=[[500, 21.85], [80.21, 21.85], [80.21, 21.86], [500, 21.85]]),          # out of range
    ])
    def test_invalid_features_excluded(self, tmp_path, bad):
        d = ad.load_bharveli(_write_fc(tmp_path, [bad, _feat("OK")]))
        assert [t["target_id"] for t in d.targets] == ["OK"] and len(d.excluded) == 1

    def test_missing_optional_values_flagged_not_filled(self, tmp_path):
        d = ad.load_bharveli(_write_fc(tmp_path, [_feat("A", area_ha=3.0)]))
        t = d.targets[0]
        assert t["uncertainty"] is None and t["geologic_setting_score"] is None
        assert "uncertainty" in t["missing_fields"] and t["centroid_lon"] is not None   # centroid computed, flagged
        assert any(i["field"] == "centroid" for i in d.issues)
        assert any(i["field"] == "area_ha" and "differs" in i["message"] for i in d.issues)

    @pytest.mark.parametrize("content", ["not json", json.dumps({"type": "FeatureCollection", "features": []}),
                                         json.dumps({"type": "Feature"})])
    def test_unusable_file_raises(self, tmp_path, content):
        p = tmp_path / ad.TARGETS_REL
        p.parent.mkdir(parents=True)
        p.write_text(content, encoding="utf-8")
        with pytest.raises(ad.AdapterError):
            ad.load_bharveli(tmp_path)

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(ad.AdapterError):
            ad.load_bharveli(tmp_path)


# ---------------------------------------------------------------------------
class TestRealAgentContracts:
    def test_validation(self, real_run):
        s = real_run["pipeline_steps"]["step1_validation"]
        o = s["outputs"]
        assert s["status"] == "SUCCESS" and o["is_valid"] and o["total_rows"] == 15 and o["duplicate_rows"] == 0
        assert o["quality_score"] == 90.0          # only penalty: 1 failed team QC check (geology vectors)
        assert o["evidence_availability"]["manganese_grade_pct"] == "UNAVAILABLE"
        assert o["evidence_availability"]["shap_feature_contributions"] == "AVAILABLE"
        assert o["priority_order_consistent_with_score"] is True

    def test_validation_without_targets_is_critical(self):
        with pytest.raises(ValidationError):
            DataValidationAgent().run({"data_mode": REAL_BHARVELI, "real_targets": []})

    def test_geological(self, real_run):
        o = real_run["pipeline_steps"]["step2_geological"]["outputs"]
        assert len(o["target_analyses"]) == 15 and o["target_analyses"][0]["target_id"] == "TGT_001"
        assert abs(sum(o["modality_importance_share"].values()) - 1) < 1e-3
        assert next(iter(o["modality_importance_share"])) == "structure"
        assert all("not mineral identification" in a["explanation"] for a in o["target_analyses"])
        assert "NOT probabilities" in o["shap_note"]

    def test_resource_never_fabricates(self, real_run):
        s = real_run["pipeline_steps"]["step2_resource"]
        o = s["outputs"]
        assert s["status"] == "PARTIAL" and o["estimates_produced"] is False and o["total_contained_mn_Mt"] is None
        assert all(a["manganese_grade_pct"] is None and a["estimated_tonnage_Mt"] is None and a["contained_mn_Mt"] is None
                   and a["grade_status"] == "UNAVAILABLE" for a in o["location_assessments"])
        assert "NOT estimates for any target" in o["official_reference_context"]["label"]
        assert set(o["future_drilling_integration"]["data_contract"]) == {"collar", "survey", "assay", "lithology", "density"}

    def test_production_risk_no_simulated_data(self, real_run):
        s = real_run["pipeline_steps"]["step2_risk"]
        o = s["outputs"]
        assert s["status"] == "PARTIAL" and o["simulated_data_used"] is False
        assert all(r["risk_level"] == "NOT_APPLICABLE" for r in o["target_level_risk"])
        ctx = o["national_supply_context"]
        assert "OFFICIAL STATISTICS" in ctx["label"]
        assert ctx["import_dependence_ratio"]["2022-23"] == round(4641809 / (2826964 + 4641809 - 1557), 4)
        assert all("plan, not actual" in v["note"] for v in ctx["moil_targets_t"].values())

    def test_decision(self, real_run):
        o = real_run["pipeline_steps"]["step3_decision"]["outputs"]
        r = o["ranked_targets"]
        assert [x["rank"] for x in r] == list(range(1, 16))
        assert all(a["composite_score"] >= b["composite_score"] for a, b in zip(r, r[1:]))
        assert o["resource_evidence_used"] is False and all(x["drilling_authorised"] is False for x in r)
        assert all(abs(sum(x["contributions"].values()) - x["composite_score"]) < 1e-4 for x in r)

    def test_recommendation(self, real_run):
        o = real_run["pipeline_steps"]["step4_recommendation"]["outputs"]
        assert len(o["target_recommendations"]) == 15
        for r in o["target_recommendations"]:
            assert r["review_status"] == "PENDING_HUMAN_REVIEW" and r["drilling_authorised"] is False
            assert r["supporting_evidence"] and "manganese_grade_pct" in r["missing_evidence"]
        assert "no drilling is authorised" in o["executive_summary"].lower()

    def test_decision_requires_geology_dependency(self, real_run):
        val = real_run["pipeline_steps"]["step1_validation"]["outputs"]
        res = ExplorationDecisionAgent().run({"data_mode": REAL_BHARVELI, "validation_outputs": val,
                                             "geological_analysis_outputs": {}})
        assert res.status == "FAILED" and "Dependency not met" in res.errors[0]

    def test_recommendation_requires_decision(self):
        res = RecommendationAgent().run({"data_mode": REAL_BHARVELI})
        assert res.status == "FAILED" and "Dependency not met" in res.errors[0]

    def test_agent_without_real_mode_fails_explicitly(self):
        class Dummy(BaseAgent):
            def _run(self, inputs):
                return {"ok": True}
        r = Dummy("Dummy").run({"data_mode": REAL_BHARVELI})
        assert r.status == "FAILED" and "does not support" in r.errors[0]


class TestBackwardCompatibility:
    @pytest.mark.parametrize("agent_cls", [DataValidationAgent, GeologicalAnalysisAgent, ResourceAssessmentAgent,
                                           ProductionRiskAgent])
    def test_simulated_outputs_identical_with_explicit_mode(self, agent_cls):
        df = pd.read_csv(SIM_CSV)
        a = agent_cls().run({"dataframe": df}).outputs
        b = agent_cls().run({"dataframe": df, "data_mode": SIMULATED}).outputs
        assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)

    def test_simulated_status_contract_unchanged(self):
        r = GeologicalAnalysisAgent().run({"dataframe": pd.read_csv(SIM_CSV)})
        assert r.status == "SUCCESS" and r.warnings == [] and "agent_status" not in r.outputs


# ---------------------------------------------------------------------------
class TestOrchestration:
    def test_real_run(self, real_run):
        assert real_run["status"] == "PARTIAL" and real_run["data_mode"] == REAL_BHARVELI and real_run["error"] is None
        steps = real_run["pipeline_steps"]
        assert set(steps) == set(rm_steps := ["step1_validation", "step2_geological", "step2_resource", "step2_risk",
                                              "step3_decision", "step4_recommendation"]) and len(rm_steps) == 6
        assert all(s["dependencies_met"] and s["attempts"] == 1 for s in steps.values())
        assert real_run["provenance"]["source_sha256"] == hashlib.sha256(GEOJSON.read_bytes()).hexdigest()
        assert real_run["execution_context"]["mode"] == REAL_BHARVELI
        assert len(real_run["audit_log"]) == 6

    def test_real_report_has_no_simulated_fields(self, real_run):
        text = json.dumps(real_run, default=str)
        assert "MN-LOC-" not in text and "total_supply_gap_kt_yr" not in text

    def test_simulated_run_provenance_fixed(self):
        r = ManganeseOrchestrator(run_id="TEST-SIMPROV").run()
        assert r["status"] == "SUCCESS" and r["data_mode"] == SIMULATED
        assert r["provenance"]["source"] == "simulated"          # was mislabelled "external" before the fix
        assert r["pipeline_steps"]["step1_validation"]["input_summary"]["source"] == "simulated"

    def test_synthetic_dataframe_labelled(self):
        r = ManganeseOrchestrator(dataframe=pd.read_csv(SYN_CSV), run_id="TEST-SYN").run()
        assert r["data_mode"] == SYNTHETIC and r["provenance"]["source"] == "synthetic"

    def test_bad_team_dir_fails_cleanly(self, tmp_path):
        r = ManganeseOrchestrator(mode=REAL_BHARVELI, team_data_dir=tmp_path, run_id="TEST-BAD").run()
        assert r["status"] == "FAILED" and "could not be loaded" in r["error"]

    def test_unknown_mode_rejected(self):
        with pytest.raises(ValueError):
            ManganeseOrchestrator(mode="MIXED")

    def test_retry_on_unexpected_error(self, monkeypatch):
        calls = {"n": 0}
        orig = GeologicalAnalysisAgent._run_real

        def flaky(self, inputs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("transient")
            return orig(self, inputs)
        monkeypatch.setattr(GeologicalAnalysisAgent, "_run_real", flaky)
        r = ManganeseOrchestrator(mode=REAL_BHARVELI, run_id="TEST-RETRY").run()
        s = r["pipeline_steps"]["step2_geological"]
        assert s["status"] == "SUCCESS" and s["attempts"] == 2

    def test_persistent_failure_not_hidden(self, monkeypatch):
        def broken(self, inputs):
            raise RuntimeError("always")
        monkeypatch.setattr(GeologicalAnalysisAgent, "_run_real", broken)
        r = ManganeseOrchestrator(mode=REAL_BHARVELI, run_id="TEST-BROKEN", max_retries=1).run()
        steps = r["pipeline_steps"]
        assert steps["step2_geological"]["status"] == "FAILED" and steps["step2_geological"]["attempts"] == 2
        assert steps["step3_decision"]["status"] == "FAILED" and not steps["step3_decision"]["dependencies_met"]
        assert r["status"] != "SUCCESS"

    def test_save_real_report_separate_folder(self, real_run, tmp_path):
        p = save_real_report(real_run, "TEST-REAL", tmp_path)
        assert p.parent == tmp_path and json.loads(p.read_text(encoding="utf-8"))["data_mode"] == REAL_BHARVELI

    def test_team_data_unmodified_by_full_run(self):
        before = _sha_tree(TEAM / "processed" / "vectors")
        ManganeseOrchestrator(mode=REAL_BHARVELI, run_id="TEST-RO").run()
        assert _sha_tree(TEAM / "processed" / "vectors") == before


# ---------------------------------------------------------------------------
class TestRealDecisionEngine:
    def test_weights_sum_to_one(self):
        assert all(abs(sum(w.values()) - 1) < 1e-9 for w in rm.SCENARIOS.values())

    def test_report(self, real_de):
        assert real_de["data_mode"] == REAL_BHARVELI and len(real_de["ranked_targets"]) == 15
        assert real_de["summary"]["agreement_with_agent5"] == {"spearman": 1.0, "same_top1": True}
        for t in real_de["ranked_targets"]:
            assert t["review_required"] and t["drilling_authorised"] is False
            assert t["reserve_status"].startswith("NOT_A_RESERVE")
            assert "estimated_tonnage_Mt" in t["missing_evidence"]
            m = t["rank_stability"]
            assert 1 <= m["rank_p05"] <= m["median_rank"] <= m["rank_p95"] <= 15

    def test_monte_carlo_reproducible(self, real_run):
        a = rm.RealDecisionEngine(real_run).run()["ranked_targets"]
        b = rm.RealDecisionEngine(real_run).run()["ranked_targets"]
        assert [x["rank_stability"] for x in a] == [x["rank_stability"] for x in b]

    def test_missing_criterion_renormalised(self):
        score, contrib, missing = rm.composite({"prospectivity": 0.9, "geologic_setting": None, "surface_analogue": 0.8,
                                                "certainty": 0.95, "brownfield_proximity": 0.5,
                                                "evidence_completeness": 0.75}, rm.SCENARIOS["baseline"])
        assert missing == ["geologic_setting"] and "geologic_setting" not in contrib
        assert abs(score - sum(contrib.values())) < 1e-9 and 0 < score < 1

    def test_scenarios_and_sensitivity(self, real_run, real_de):
        g = rm.RealDecisionEngine(real_run, scenario="geology_focus").run()
        assert g["weights"]["geologic_setting"] == 0.35
        assert min(s["spearman_vs_baseline"] for s in real_de["sensitivity"]) > 0.9

    def test_rejects_simulated_result_and_bad_scenario(self, real_run):
        with pytest.raises(rm.RealDecisionError):
            rm.RealDecisionEngine({"data_mode": SIMULATED})
        with pytest.raises(rm.RealDecisionError):
            rm.RealDecisionEngine(real_run, scenario="aggressive")

    def test_failed_validation_has_no_ranking(self):
        with pytest.raises(rm.RealDecisionError):
            rm.RealDecisionEngine({"data_mode": REAL_BHARVELI, "pipeline_steps": {}}).run()


# ---------------------------------------------------------------------------
class TestHumanReviewReal:
    def test_record_real_target(self, real_de):
        from dashboard.services.review_service import NEEDS_MORE_EVIDENCE, ReviewError, ReviewStore
        s = ReviewStore()
        t = real_de["ranked_targets"][0]
        with pytest.raises(ReviewError):
            s.record(t["target_id"], NEEDS_MORE_EVIDENCE, "Reviewer", "")      # comment required
        row = s.record(t["target_id"], NEEDS_MORE_EVIDENCE, "Reviewer", "Need soil geochemistry first.",
                       stage4_run_id="TEST-REAL", strategic_priority_score=t["composite_score"],
                       final_tier=t["decision_tier"])
        h = s.history(t["target_id"])
        assert row["drilling_authorised"] is False and len(h) == 1 and h.iloc[0]["final_tier"] == t["decision_tier"]
        assert s.status_for(["TGT_002"])["TGT_002"] == "PENDING_HUMAN_REVIEW"


# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def report():
    from generative_ai.validation_report import build_report
    return build_report()


class TestSyntheticValidation:
    def test_report(self, report):
        assert report["data_mode"] == SYNTHETIC and "not geological observations" in report["disclaimer"]
        assert report["schema_and_constraints"]["total_violations"] == 0
        assert report["schema_and_constraints"]["all_rows_labelled_synthetic"]
        assert report["acceptance_criteria"]["passed"] == report["acceptance_criteria"]["total"] == 17
        assert report["memorisation"]["exact_copies"] == 0 and report["memorisation"]["dcr_to_seed_nn_ratio"] > 0.5
        assert report["reproducibility"]["strategy"] == "zone_hierarchical"
        assert len(report["distribution_tests"]) == 11

    def test_schema_check_detects_violations(self):
        from generative_ai.validation_report import SCHEMA, schema_checks
        df = pd.read_csv(SYN_CSV).head(20).copy()
        df.loc[0, "latitude"] = 99.0
        df.loc[1, "geological_zone"] = "Atlantis"
        r = schema_checks(df, json.loads(SCHEMA.read_text(encoding="utf-8")))
        assert r["columns"]["latitude"]["above_max"] == 1 and r["columns"]["geological_zone"]["invalid_category"] == 1

    def test_memorisation_detects_copies(self):
        from generative_ai.validation_report import memorisation_check
        seed = pd.read_csv(SIM_CSV).head(60)
        m = memorisation_check(seed, seed.copy())
        assert m["exact_copies"] == 60 and m["dcr_median"] == 0


# ---------------------------------------------------------------------------
def _page(module, fn):
    from streamlit.testing.v1 import AppTest
    return AppTest.from_string(f"import sys\nsys.path.insert(0, r'{BASE_DIR}')\nfrom dashboard.views import {module}\n"
                               f"{module}.{fn}()\n", default_timeout=180)


class TestDashboardPages:
    @pytest.mark.parametrize("fn", ["render_ranking", "render_target", "render_trace", "render_synthetic_quality",
                                    "render_provenance"])
    def test_new_pages_render(self, fn):
        at = _page("real_pages", fn).run()
        assert not at.exception, [e.value for e in at.exception]

    def test_ranking_shows_agent_outputs(self):
        at = _page("real_pages", "render_ranking").run()
        m = {x.label: x.value for x in at.metric}
        assert m["Targets ranked"] == "15" and m["Top target"] == "TGT_001"
        assert any("REAL BHARVELI DATA" in x.value for x in at.markdown)

    def test_target_selection(self):
        at = _page("real_pages", "render_target").run()
        at.selectbox(key="ta_target").set_value("TGT_004").run()
        assert not at.exception
        assert any("UNAVAILABLE" in w.value for w in at.warning)

    def test_trace_switches_mode(self):
        at = _page("real_pages", "render_trace").run()
        assert {x.label: x.value for x in at.metric}["Agents executed"] == "6"
        at.radio(key="tr_mode").set_value("SIMULATED").run()
        assert not at.exception

    @pytest.mark.parametrize("module", ["resource", "risk", "decision", "human_review", "recommendations",
                                        "control_centre", "overview"])
    def test_existing_pages_with_real_tab(self, module):
        at = _page(module, "render").run()
        assert not at.exception, [e.value for e in at.exception]
        assert any("REAL" in t.label for t in at.tabs) or module == "overview"

    def test_real_review_form_records(self):
        from dashboard.services.review_service import REJECT, ReviewStore
        at = _page("human_review", "render").run()
        at.text_input(key="rr_reviewer").input("Examiner")
        at.radio(key="rr_decision").set_value(REJECT)
        at.text_area(key="rr_comment").input("Too small; likely noise.")
        next(b for b in at.button if b.label == "Record review decision").click().run()
        assert not at.exception
        h = ReviewStore().history("TGT_001")
        assert len(h) == 1 and h.iloc[0]["decision"] == REJECT and not h.iloc[0]["drilling_authorised"]

    def test_full_app_navigation(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(BASE_DIR / "app.py"), default_timeout=180).run()
        assert not at.exception
        side = " ".join(m.value for m in at.sidebar.markdown)
        assert "REAL BHARVELI DATA" in side and "SIMULATED DATA" in side and "SYNTHETIC (GENERATED) DATA" in side
