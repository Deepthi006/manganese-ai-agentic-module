"""
tests/test_stage5_decision_engine.py
=====================================
Stage 5 — Decision Engine tests.

Uses the real 500-row simulated dataset and real Stage 4 orchestrator output.
All file writes go to pytest's tmp_path (outputs/ is never touched).

Run:  python -m pytest tests/test_stage5_decision_engine.py -v
"""

import copy
import json
import math
import pathlib
import subprocess
import sys

import pandas as pd
import pytest

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from decision_engine.config import CRITERIA, DecisionConfig, get_config, SCENARIOS
from decision_engine.engine import DecisionEngine, CSV_COLUMNS, targets_to_frame
from decision_engine.inputs import DecisionInputError, build_inputs
from decision_engine.scoring import (
    decompose_risk, production_risk_criterion, score_locations,
    TIER_PRIORITY, TIER_REVIEW,
)

SIMULATED_CSV = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"


# ---------------------------------------------------------------------------
# Fixtures (real Stage 4 runs; nothing saved to outputs/)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def full_df():
    return pd.read_csv(SIMULATED_CSV)


@pytest.fixture(scope="module")
def stage4_result(full_df):
    from engine.orchestrator import ManganeseOrchestrator
    result = ManganeseOrchestrator(dataframe=full_df, run_id="TEST-S5-FULL").run()
    assert result["status"] == "SUCCESS"
    return result


@pytest.fixture(scope="module")
def engine(stage4_result, full_df):
    return DecisionEngine(stage4_result, dataframe=full_df)


@pytest.fixture(scope="module")
def report(engine):
    return engine.run()


@pytest.fixture(scope="module")
def targets(report):
    return report["ranked_targets"]


def _all_recommendations(report):
    r = report["recommendations"]
    return r["target_recommendations"] + r["portfolio_recommendations"] + r["review_required_items"]


# ---------------------------------------------------------------------------
# 1. Configuration
# ---------------------------------------------------------------------------
class TestConfig:
    def test_default_weights_match_approved_values(self):
        cfg = get_config()
        assert cfg.criterion_weights == {
            "geological_potential": 0.30, "resource_quality": 0.30,
            "resource_confidence": 0.15, "production_supply_risk": 0.25,
        }

    def test_weights_labelled_experimental(self):
        assert "EXPERIMENTAL" in get_config().weights_status
        assert "not scientifically validated" in get_config().weights_status

    def test_all_weight_groups_sum_to_one(self):
        cfg = get_config()
        for group in (cfg.criterion_weights, cfg.geology_subweights,
                      cfg.resource_subweights, cfg.confidence_subweights):
            assert math.isclose(sum(group.values()), 1.0)

    def test_weights_not_summing_to_one_rejected(self):
        with pytest.raises(ValueError):
            get_config().with_criterion_weights({c: 0.5 for c in CRITERIA})

    def test_negative_weight_rejected(self):
        w = {"geological_potential": 0.6, "resource_quality": 0.3,
             "resource_confidence": 0.35, "production_supply_risk": -0.25}
        with pytest.raises(ValueError):
            get_config().with_criterion_weights(w)

    def test_missing_criterion_rejected(self):
        with pytest.raises(ValueError):
            get_config().with_criterion_weights({"geological_potential": 1.0})

    def test_invalid_supply_effect_rejected(self):
        with pytest.raises(ValueError):
            get_config(supply_shortage_effect="double")

    def test_invalid_thresholds_rejected(self):
        with pytest.raises(ValueError):
            get_config(priority_threshold=30.0, promising_threshold=40.0)

    def test_unknown_scenario_rejected(self):
        with pytest.raises(ValueError):
            get_config("no_such_scenario")

    def test_all_scenarios_valid(self):
        for name in SCENARIOS:
            assert get_config(name).scenario_name == name

    def test_weights_configurable(self, stage4_result, full_df):
        w = {"geological_potential": 0.55, "resource_quality": 0.15,
             "resource_confidence": 0.15, "production_supply_risk": 0.15}
        rep = DecisionEngine(stage4_result, config=get_config().with_criterion_weights(w),
                             dataframe=full_df).run()
        assert rep["configuration"]["criterion_weights"] == w
        t = rep["ranked_targets"][0]
        assert t["score_breakdown"]["geological_potential"]["weight"] == 0.55


# ---------------------------------------------------------------------------
# 2. Inputs from Stage 4
# ---------------------------------------------------------------------------
class TestInputs:
    def test_uses_all_500_locations(self, engine):
        assert len(engine.inputs.locations) == 500

    def test_real_dataset_columns_present(self, engine):
        for col in ("prospectivity_score", "rock_type", "contained_mn_Mt",
                    "risk_score", "confidence_factor", "resource_category"):
            assert col in engine.inputs.locations.columns

    def test_failed_stage4_rejected(self, stage4_result, full_df):
        bad = copy.deepcopy(stage4_result)
        bad["status"] = "FAILED"
        with pytest.raises(DecisionInputError):
            build_inputs(bad, full_df)

    def test_missing_required_step_rejected(self, stage4_result, full_df):
        bad = copy.deepcopy(stage4_result)
        del bad["pipeline_steps"]["step2_resource"]
        with pytest.raises(DecisionInputError):
            build_inputs(bad, full_df)

    def test_failed_required_step_rejected(self, stage4_result, full_df):
        bad = copy.deepcopy(stage4_result)
        bad["pipeline_steps"]["step2_risk"]["status"] = "FAILED"
        with pytest.raises(DecisionInputError):
            build_inputs(bad, full_df)

    def test_real_validation_failure_rejected(self, full_df):
        from engine.orchestrator import ManganeseOrchestrator
        res = ManganeseOrchestrator(dataframe=full_df.drop(columns=["manganese_grade_pct"]),
                                    run_id="TEST-S5-FAIL").run()
        with pytest.raises(DecisionInputError):
            DecisionEngine(res, dataframe=full_df)

    def test_mismatched_dataset_rejected(self, stage4_result, full_df):
        df = full_df.copy()
        df.loc[0, "manganese_grade_pct"] += 5.0
        with pytest.raises(DecisionInputError):
            build_inputs(stage4_result, df)

    def test_dataset_missing_column_rejected(self, stage4_result, full_df):
        with pytest.raises(DecisionInputError):
            build_inputs(stage4_result, full_df.drop(columns=["rock_type"]))

    def test_saved_stage4_json_gives_same_ranking(self, stage4_result, report, tmp_path):
        path = tmp_path / "stage4.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(stage4_result, f, default=str)
        rep2 = DecisionEngine.from_report_file(path, dataset_path=SIMULATED_CSV).run()
        assert [t["location_id"] for t in rep2["ranked_targets"]] == \
               [t["location_id"] for t in report["ranked_targets"]]

    def test_subset_run_consistent(self, full_df):
        eng = DecisionEngine.from_orchestrator(dataframe=full_df.head(50), run_id="TEST-S5-50")
        rep = eng.run()
        assert rep["report_metadata"]["locations_scored"] == 50


# ---------------------------------------------------------------------------
# 3. Scoring and ranking
# ---------------------------------------------------------------------------
class TestScoring:
    def test_500_targets_unique_ranks(self, targets):
        assert len(targets) == 500
        assert [t["rank"] for t in targets] == list(range(1, 501))
        assert len({t["location_id"] for t in targets}) == 500

    def test_sorted_by_strategic_score(self, targets):
        s = [t["strategic_priority_score"] for t in targets]
        assert s == sorted(s, reverse=True)

    def test_scores_in_range(self, targets):
        for t in targets:
            assert 0 <= t["strategic_priority_score"] <= 100
            assert 0 <= t["geological_prospectivity_score"] <= 100
            for c in CRITERIA:
                assert 0 <= t["score_breakdown"][c]["normalised"] <= 1

    def test_breakdown_sums_to_total(self, targets):
        for t in targets:
            pts = sum(t["score_breakdown"][c]["contribution_points"] for c in CRITERIA)
            assert abs(pts - t["strategic_priority_score"]) < 0.01

    def test_contribution_equals_weight_times_value(self, targets):
        for t in targets[:50]:
            for c in CRITERIA:
                b = t["score_breakdown"][c]
                assert abs(b["weight"] * b["normalised"] * 100 - b["contribution_points"]) < 0.01

    def test_geological_score_equals_geological_criterion(self, targets):
        for t in targets:
            assert abs(t["geological_prospectivity_score"]
                       - t["score_breakdown"]["geological_potential"]["normalised"] * 100) < 0.01

    def test_geological_score_independent_of_production_risk(self, stage4_result, full_df, targets):
        mutated = copy.deepcopy(stage4_result)
        for r in mutated["pipeline_steps"]["step2_risk"]["outputs"]["location_risks"]:
            r["risk_score"] = 99.0
        alt = {t["location_id"]: t for t in DecisionEngine(mutated, dataframe=full_df).run()["ranked_targets"]}
        changed_strategic = 0
        for t in targets:
            assert t["geological_prospectivity_score"] == alt[t["location_id"]]["geological_prospectivity_score"]
            changed_strategic += t["strategic_priority_score"] != alt[t["location_id"]]["strategic_priority_score"]
        assert changed_strategic > 0

    def test_deterministic(self, engine, targets):
        again = engine.run()["ranked_targets"]
        assert [(t["location_id"], t["strategic_priority_score"]) for t in again] == \
               [(t["location_id"], t["strategic_priority_score"]) for t in targets]

    def test_fixed_normalisation_independent_of_other_rows(self, engine, targets):
        sub = copy.copy(engine.inputs)
        sub.locations = engine.inputs.locations.head(20).copy()
        sub_scores = {t["location_id"]: t["strategic_priority_score"]
                      for t in score_locations(sub, engine.config)}
        full = {t["location_id"]: t["strategic_priority_score"] for t in targets}
        for loc, s in sub_scores.items():
            assert s == full[loc]

    def test_zero_value_is_not_treated_as_missing(self, engine):
        sub = copy.copy(engine.inputs)
        sub.locations = engine.inputs.locations.head(3).copy()
        sub.locations.loc[0, "prospectivity_score"] = 0.0
        t = {x["location_id"]: x for x in score_locations(sub, engine.config)}[sub.locations.loc[0, "location_id"]]
        assert t["score_breakdown"]["geological_potential"]["components"]["prospectivity_score"] == 0.0
        assert "geology:prospectivity_score" not in t["missing_evidence"]

    def test_tiers_follow_thresholds(self, targets):
        cfg = get_config()
        for t in targets:
            s = t["strategic_priority_score"]
            expected = ("PRIORITY" if s >= cfg.priority_threshold else
                        "PROMISING" if s >= cfg.promising_threshold else "LOW_PRIORITY")
            assert t["score_tier"] == expected

    def test_geological_rank_unique(self, targets):
        assert sorted(t["geological_rank"] for t in targets) == list(range(1, 501))


# ---------------------------------------------------------------------------
# 4. Production risk decomposition and interpretation
# ---------------------------------------------------------------------------
class TestRiskInterpretation:
    def test_decomposition_reconstructs_agent_score(self, targets):
        for t in targets:
            pr = t["production_risk"]
            assert abs(pr["supply_shortage_points"] + pr["operational_data_risk_points"]
                       - pr["agent_risk_score"]) < 0.01

    def test_no_shortage_when_no_gap(self, targets):
        for t in targets:
            if t["production_risk"]["supply_gap_kt_yr"] == 0:
                assert t["production_risk"]["supply_shortage_points"] < 0.01

    def test_decrease_effect_equals_stage4_inversion(self, targets):
        for t in targets[:100]:
            pr = t["production_risk"]
            val, _ = production_risk_criterion(pr, "decrease")
            assert abs(val - (1 - pr["agent_risk_score"] / 100)) < 1e-3

    def test_increase_effect_rewards_shortage(self):
        low = decompose_risk(risk_score=30.0, uncertainty_pct=30.0, stage="Prospect")
        high = decompose_risk(risk_score=60.0, uncertainty_pct=30.0, stage="Prospect")
        assert high["supply_shortage_severity"] > low["supply_shortage_severity"]
        assert production_risk_criterion(high, "increase")[0] > production_risk_criterion(low, "increase")[0]
        assert production_risk_criterion(high, "decrease")[0] < production_risk_criterion(low, "decrease")[0]

    def test_operational_risk_always_lowers_priority(self):
        safe = decompose_risk(risk_score=20.0, uncertainty_pct=10.0, stage="Pre-feasibility")
        risky = decompose_risk(risk_score=20.0 + 100 * 0.3 * 0.5, uncertainty_pct=60.0, stage="Pre-feasibility")
        for effect in ("increase", "decrease", "neutral"):
            assert production_risk_criterion(risky, effect)[0] < production_risk_criterion(safe, effect)[0]

    def test_neutral_ignores_shortage(self):
        a = decompose_risk(risk_score=30.0, uncertainty_pct=30.0, stage="Prospect")
        b = decompose_risk(risk_score=60.0, uncertainty_pct=30.0, stage="Prospect")
        assert production_risk_criterion(a, "neutral")[0] == production_risk_criterion(b, "neutral")[0]

    def test_interpretation_explained_in_report(self, report):
        interp = report["production_risk_report"]["interpretation"]
        assert interp["supply_shortage_effect"] == "increase"
        assert "STRATEGIC NEED" in interp["effect_on_strategic_priority"]
        assert interp["effect_on_geological_prospectivity"].startswith("None")


# ---------------------------------------------------------------------------
# 5. Gating rules and missing evidence
# ---------------------------------------------------------------------------
class TestGating:
    def test_anomalous_record_flagged_review(self, engine):
        inp = copy.copy(engine.inputs)
        inp.geological = copy.deepcopy(engine.inputs.geological)
        loc = engine.inputs.locations.loc[0, "location_id"]
        inp.geological["anomalous_records"] = [loc]
        t = {x["location_id"]: x for x in score_locations(inp, engine.config)}[loc]
        assert t["final_tier"] == TIER_REVIEW
        assert any("anomalous" in r for r in t["gating_reasons"])

    def test_inferred_high_uncertainty_cannot_be_priority(self, engine):
        cfg = get_config(priority_threshold=30.0, promising_threshold=20.0)
        ts = score_locations(engine.inputs, cfg)
        gated = [t for t in ts if t["score_tier"] == TIER_PRIORITY
                 and t["evidence"]["resource_category"] == "Inferred"
                 and t["evidence"]["resource_uncertainty_pct"] > 60]
        assert gated, "expected some Inferred >60% targets above the lowered threshold"
        for t in gated:
            assert t["final_tier"] == TIER_REVIEW
        assert not any(t["final_tier"] == TIER_PRIORITY and t["evidence"]["resource_category"] == "Inferred"
                       and t["evidence"]["resource_uncertainty_pct"] > 60 for t in ts)

    def test_missing_rock_evidence_not_invented(self, engine):
        inp = copy.copy(engine.inputs)
        inp.locations = engine.inputs.locations.head(5).copy()
        inp.locations.loc[0, "rock_type"] = "Unrecorded Rock"
        t = {x["location_id"]: x for x in score_locations(inp, engine.config)}[inp.locations.loc[0, "location_id"]]
        comp = t["score_breakdown"]["geological_potential"]
        assert comp["components"]["rock_mn_potential"] is None
        assert comp["effective_subweights"]["rock_mn_potential"] == 0.0
        assert "geology:rock_mn_potential" in t["missing_evidence"]
        assert t["final_tier"] == TIER_REVIEW

    def test_no_review_flags_on_clean_data(self, targets):
        # The real dataset has no anomalies and complete evidence.
        assert all(not t["missing_evidence"] for t in targets)


# ---------------------------------------------------------------------------
# 6. Mandatory human review
# ---------------------------------------------------------------------------
class TestHumanReview:
    def test_every_target_requires_review(self, targets):
        for t in targets:
            assert t["human_review_required"] is True
            assert t["drilling_authorised"] is False

    def test_every_recommendation_requires_review(self, report):
        recs = _all_recommendations(report)
        assert recs
        for r in recs:
            assert r["requires_human_review"] is True
            assert r["drilling_authorised"] is False

    def test_report_level_policy(self, report):
        hr = report["human_review"]
        assert hr["mandatory"] is True and hr["drilling_authorised"] is False

    def test_no_drilling_authorisation_anywhere(self, report):
        text = json.dumps(report, default=str)
        assert '"drilling_authorised": true' not in text
        assert "drilling is authorised" not in text.lower()

    def test_disclaimer_mentions_experimental_and_simulated(self, report):
        d = report["report_metadata"]["disclaimer"]
        assert "SIMULATED" in d and "EXPERIMENTAL" in d


# ---------------------------------------------------------------------------
# 7. Resource uncertainty
# ---------------------------------------------------------------------------
class TestUncertainty:
    def test_ranges_ordered(self, report):
        for u in report["resource_uncertainty"]["locations"]:
            for key in ("tonnage_Mt_range", "contained_mn_Mt_range"):
                r = u[key]
                assert 0 <= r["low"] <= r["base"] <= r["high"]

    def test_category_counts_match_agent(self, report, stage4_result):
        agent = stage4_result["pipeline_steps"]["step2_resource"]["outputs"]["resource_category_counts"]
        mine = {k: v["count"] for k, v in report["resource_uncertainty"]["by_resource_category"].items()}
        assert mine == {k: v for k, v in agent.items() if v}

    def test_total_contained_matches_agent(self, report):
        p = report["resource_uncertainty"]["portfolio"]
        assert abs(p["total_contained_mn_Mt"] - p["agent_total_contained_mn_Mt"]) < 0.01

    def test_category_shares_sum_to_100(self, report):
        shares = [v["share_of_contained_mn_pct"] for v in report["resource_uncertainty"]["by_resource_category"].values()]
        assert abs(sum(shares) - 100) < 0.1


# ---------------------------------------------------------------------------
# 8. Production risk report
# ---------------------------------------------------------------------------
class TestRiskReport:
    def test_level_counts_match_agent(self, report):
        rr = report["production_risk_report"]
        assert rr["risk_level_counts"] == rr["agent_risk_level_counts"]

    def test_zone_gaps_sum_to_agent_total(self, report, stage4_result):
        total = stage4_result["pipeline_steps"]["step2_risk"]["outputs"]["total_supply_gap_kt_yr"]
        zones = report["production_risk_report"]["by_zone"]
        assert abs(sum(z["total_supply_gap_kt_yr"] for z in zones.values()) - total) < 0.5

    def test_stage_groups_cover_all_locations(self, report):
        assert sum(g["locations"] for g in report["production_risk_report"]["by_exploration_stage"].values()) == 500

    def test_hotspots_meet_criteria(self, report):
        cfg = get_config()
        for h in report["production_risk_report"]["high_priority_high_risk_targets"]:
            assert h["strategic_priority_score"] >= cfg.promising_threshold
            assert h["risk_level"] in ("CRITICAL", "HIGH")


# ---------------------------------------------------------------------------
# 9. Recommendations
# ---------------------------------------------------------------------------
class TestRecommendations:
    def test_top_n_cards(self, report, targets):
        cards = report["recommendations"]["target_recommendations"]
        assert len(cards) == get_config().top_n_recommendations
        assert [c["location_id"] for c in cards] == [t["location_id"] for t in targets[:len(cards)]]

    def test_cards_cite_score_evidence(self, report, targets):
        by_id = {t["location_id"]: t for t in targets}
        for c in report["recommendations"]["target_recommendations"]:
            contribs = c["evidence"]["score_contributions"]
            assert abs(sum(contribs.values()) - by_id[c["location_id"]]["strategic_priority_score"]) < 0.01
            assert c["location_id"] in c["explanation"] and "pts" in c["explanation"]
            assert "Human" in c["explanation"] or "human" in c["explanation"]

    def test_portfolio_recommendations_have_evidence(self, report):
        for r in report["recommendations"]["portfolio_recommendations"]:
            assert r["text"] and isinstance(r["evidence"], dict) and r["evidence"]

    def test_grade_evidence_reflects_agent_output(self, report, stage4_result):
        econ = stage4_result["pipeline_steps"]["step2_resource"]["outputs"]["portfolio_summary"]["economic_prospects_count"]
        rec = next(r for r in report["recommendations"]["portfolio_recommendations"] if r["type"] == "grade_evidence")
        assert rec["evidence"]["economic_prospects_count"] == econ


# ---------------------------------------------------------------------------
# 10. Sensitivity and Stage 4 comparison
# ---------------------------------------------------------------------------
class TestSensitivity:
    def test_weight_runs(self, report):
        sw = report["sensitivity_analysis"]["weights"]
        assert len(sw["runs"]) == 2 * len(CRITERIA)
        for run in sw["runs"]:
            assert math.isclose(sum(run["weights"].values()), 1.0, abs_tol=1e-3)
            assert -1 <= run["spearman_vs_baseline"] <= 1
            assert 0 <= run["top10_overlap"] <= 10
        assert sw["robustness"] in ("HIGH", "MODERATE", "LOW")

    def test_supply_effect_alternatives(self, report):
        alts = report["sensitivity_analysis"]["supply_shortage_interpretation"]["alternatives"]
        assert set(alts) == {"decrease", "neutral"}

    def test_stage4_comparison_available(self, report):
        cmp = report["stage4_comparison"]
        assert cmp["available"] is True
        assert -1 <= cmp["spearman_rank_correlation"] <= 1

    def test_stage4_comparison_optional(self, stage4_result, full_df):
        no_dec = copy.deepcopy(stage4_result)
        del no_dec["pipeline_steps"]["step3_decision"]
        rep = DecisionEngine(no_dec, dataframe=full_df).run()
        assert rep["stage4_comparison"]["available"] is False
        assert len(rep["ranked_targets"]) == 500


# ---------------------------------------------------------------------------
# 11. Persistence and CLI
# ---------------------------------------------------------------------------
class TestPersistence:
    def test_save_report_json_and_csv(self, report, tmp_path):
        paths = DecisionEngine.save_report(report, tmp_path)
        loaded = json.loads(paths["json"].read_text(encoding="utf-8"))
        assert len(loaded["ranked_targets"]) == 500
        df = pd.read_csv(paths["csv"])
        assert list(df.columns) == CSV_COLUMNS
        assert len(df) == 500
        assert (df["drilling_authorised"] == False).all()   # noqa: E712
        assert (df["human_review_required"] == True).all()  # noqa: E712

    def test_targets_frame_rank_order(self, targets):
        df = targets_to_frame(targets)
        assert df["rank"].tolist() == list(range(1, 501))

    def test_cli_from_report(self, stage4_result, tmp_path):
        path = tmp_path / "stage4.json"
        path.write_text(json.dumps(stage4_result, default=str), encoding="utf-8")
        out = tmp_path / "out"
        proc = subprocess.run(
            [sys.executable, str(BASE_DIR / "run_stage5.py"), "--from-report", str(path),
             "--dataset", str(SIMULATED_CSV), "--output-dir", str(out)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"},
            timeout=120,
        )
        assert proc.returncode == 0, proc.stderr[-2000:]
        assert list(out.glob("decision_report_*.json")) and list(out.glob("ranked_targets_*.csv"))
