"""
tests/test_stage2_hierarchical.py
==================================
Stage 2 — zone_hierarchical strategy tests (approved acceptance criteria; not to be relaxed).

Zone criteria (same as zone_conditional):
  exact zone quotas; zone mean grade within 3 SE; Bastar_Craton top; {Chindwara_Belt,
  Vizag_Shelf} bottom two; {Eastern_Ghats_Belt, Dhalbhum_Formation} middle two;
  Spearman of zone means >= 0.8; high-cluster share within ±0.12; 100 % coordinates
  inside Stage 1 zone boxes; no value outside zone observed ranges;
  boundary mass (within 0.2 pp of original zone min/max grade) <= 2 %  (STRICT)
New criteria:
  grade share inside the original's empty gap (18.39–26.84 %) <= 1 %
  grade KS statistic <= 0.122
  |corr(grade, prospectivity) - original| <= 0.10
  within-cluster corr(grade, iron) <= -0.8 in both clusters
  each rock type's mean magnetic intensity and mean prospectivity within 3 SE of original
  corr(high-magnetic rock group, magnetic intensity) >= 0.7
Plus robustness, reproducibility, privacy and downstream checks.

Requires SDV (mn-stage2 environment); skipped automatically otherwise. In-memory only.
"""

import json
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sdv", reason="SDV not installed")

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from scipy.stats import ks_2samp

from generative_ai.quality_evaluation import compare_rock_statistics, compare_zone_statistics
from generative_ai.synthetic_generator import (
    STRATEGIES, ZONE_STRATEGIES, build_sdv_metadata, load_and_preprocess, postprocess_synthetic,
    train_zone_hierarchical,
)
from generative_ai.zone_conditional import (
    ZoneConditionalSynthesizer, ZoneHierarchicalSynthesizer, detect_grade_clusters,
    select_rock_effect_columns, select_scaled_columns,
)

G, Z, R, M, P, FE = ("manganese_grade_pct", "geological_zone", "rock_type",
                     "magnetic_intensity_nT", "prospectivity_score", "iron_content_pct")
N = 500
NUMERIC = ["latitude", "longitude", "depth_to_ore_m", "iron_content_pct", "manganese_grade_pct",
           "magnetic_intensity_nT", "prospectivity_score", "estimated_tonnage_Mt",
           "resource_uncertainty_pct", "predicted_production_kt_yr", "expected_demand_kt_yr"]


@pytest.fixture(scope="module")
def data():
    return load_and_preprocess()


@pytest.fixture(scope="module")
def orig(data):
    return data[0]


@pytest.fixture(scope="module")
def fitted(data):
    return train_zone_hierarchical(data[1])


@pytest.fixture(scope="module")
def raw(fitted):
    fitted.reset_sampling()
    return fitted.sample(num_rows=N)


@pytest.fixture(scope="module")
def syn(raw):
    return postprocess_synthetic(raw, n_records=N)


@pytest.fixture(scope="module")
def zstats(orig, syn):
    return compare_zone_statistics(orig, syn)


@pytest.fixture(scope="module")
def rstats(orig, syn):
    return compare_rock_statistics(orig, syn)


@pytest.fixture(scope="module")
def clusters(orig):
    return detect_grade_clusters(orig[G])


def _zone_means(df):
    return df.groupby(Z)[G].mean()


# ---------------------------------------------------------------------------
# Level-1 (pooled) estimates
# ---------------------------------------------------------------------------
class TestLevel1:
    def test_cluster_split_detected_from_data(self, clusters):
        assert clusters is not None
        assert clusters["low_max"] == pytest.approx(18.386, abs=1e-3)
        assert clusters["high_min"] == pytest.approx(26.838, abs=1e-3)

    def test_cluster_detection_falls_back_on_unimodal_data(self):
        rng = np.random.default_rng(0)
        assert detect_grade_clusters(rng.normal(25, 5, 500)) is None

    def test_cluster_detection_on_artificial_bimodal_data(self):
        rng = np.random.default_rng(1)
        v = np.concatenate([rng.uniform(10, 15, 200), rng.uniform(25, 30, 200)])
        c = detect_grade_clusters(v)
        assert c is not None and 15 <= c["split"] <= 25

    def test_rock_effect_columns_selected_by_data_test(self, fitted):
        assert fitted.rock_effect_columns_ == [M, P]

    def test_no_rock_effect_columns_when_labels_shuffled(self, data):
        df = data[1].copy()
        df[R] = df[R].sample(frac=1, random_state=3).values
        cands = [c for c in df.select_dtypes("number").columns if c != G]
        assert select_rock_effect_columns(df, R, cands) == []

    def test_describe_is_json_serialisable(self, fitted):
        json.dumps(fitted.describe())

    def test_fallback_fit_without_clusters(self, data):
        df = data[1].copy()
        rng = np.random.default_rng(5)
        df[G] = rng.normal(24, 3, len(df)).clip(13.2, 31.9).round(3)   # unimodal: no clear gap
        s = ZoneHierarchicalSynthesizer(metadata_builder=build_sdv_metadata).fit(df)
        assert s.grade_clusters_ is None
        out = s.sample(num_rows=60)
        assert len(out) == 60 and list(out.columns) == list(df.columns)


# ---------------------------------------------------------------------------
# C1–C3 corrections
# ---------------------------------------------------------------------------
class TestCorrections:
    def test_c1_exact_per_zone_cluster_counts(self, orig, syn, clusters):
        o = orig.groupby(Z)[G].apply(lambda x: int((x > clusters["split"]).sum())).to_dict()
        s = syn.groupby(Z)[G].apply(lambda x: int((x > clusters["split"]).sum())).to_dict()
        assert s == o, (o, s)

    def test_c2_cluster_effect_columns_selected_by_rule(self, fitted):
        assert fitted.cluster_effect_columns_ == [P]

    def test_c3_scaled_columns_selected_by_rule(self, fitted):
        assert list(fitted.rock_sds_) == [M]

    def test_cluster_rule_on_artificial_data(self):
        rng = np.random.default_rng(7)
        g = np.repeat(["low", "high"], 200)
        df = pd.DataFrame({"g": g, "dep": np.where(g == "high", 10.0, 0.0) + rng.normal(0, 1, 400),
                           "indep": rng.normal(0, 1, 400)})
        assert select_rock_effect_columns(df, "g", ["dep", "indep"]) == ["dep"]

    def test_spread_rule_on_artificial_data(self):
        rng = np.random.default_rng(8)
        g = np.repeat(["a", "b", "c"], 150)
        df = pd.DataFrame({"g": g, "hetero": rng.normal(0, 1, 450) * np.repeat([1.0, 3.0, 1.0], 150),
                           "homo": rng.normal(0, 1, 450)})
        assert select_scaled_columns(df, "g", ["hetero", "homo"]) == ["hetero"]

    def test_informational_metrics_reported(self, rstats):
        info = rstats["informational"]
        assert set(info["prospectivity_high_minus_low"]) == {"orig", "syn"}
        assert len(info["magnetic_sd_by_rock"]) == 7


# ---------------------------------------------------------------------------
# Zone criteria (unchanged from zone_conditional)
# ---------------------------------------------------------------------------
class TestZoneCriteria:
    def test_zone_counts_exact(self, syn, orig):
        assert syn[Z].value_counts().to_dict() == orig[Z].value_counts().to_dict()

    def test_zone_means_within_3se(self, orig, syn):
        failures = {}
        for z, grp in orig.groupby(Z):
            se = grp[G].std() / np.sqrt(len(grp))
            diff = syn.loc[syn[Z] == z, G].mean() - grp[G].mean()
            if abs(diff) > 3 * se:
                failures[z] = f"diff {diff:+.3f} pp > 3·SE {3 * se:.3f}"
        assert not failures, failures

    def test_top_zone_is_bastar(self, syn):
        assert _zone_means(syn).idxmax() == "Bastar_Craton", _zone_means(syn).round(2).to_dict()

    def test_bottom_two_zones(self, syn):
        assert set(_zone_means(syn).nsmallest(2).index) == {"Chindwara_Belt", "Vizag_Shelf"}

    def test_middle_two_zones(self, syn):
        order = _zone_means(syn).sort_values(ascending=False).index.tolist()
        assert set(order[1:3]) == {"Eastern_Ghats_Belt", "Dhalbhum_Formation"}, order

    def test_zone_rank_spearman_at_least_0_8(self, orig, syn):
        assert _zone_means(orig).rank().corr(_zone_means(syn).rank()) >= 0.8

    def test_high_cluster_share_within_0_12(self, orig, syn):
        o = orig.groupby(Z)[G].apply(lambda x: (x > 24).mean())
        s = syn.groupby(Z)[G].apply(lambda x: (x > 24).mean())
        assert ((s - o).abs() <= 0.12).all(), (s - o).round(3).to_dict()

    def test_coordinates_inside_stage1_bounding_boxes(self, syn):
        from data_generation.simulate_dataset import GEOLOGICAL_ZONES
        ok = syn.apply(lambda r: GEOLOGICAL_ZONES[r[Z]]["lat_range"][0] <= r.latitude <= GEOLOGICAL_ZONES[r[Z]]["lat_range"][1]
                       and GEOLOGICAL_ZONES[r[Z]]["lon_range"][0] <= r.longitude <= GEOLOGICAL_ZONES[r[Z]]["lon_range"][1], axis=1)
        assert ok.all(), f"{(~ok).sum()} rows outside their zone box"

    def test_all_numeric_values_inside_zone_observed_range(self, orig, syn):
        bad = {}
        for z, o in orig.groupby(Z):
            s = syn[syn[Z] == z]
            for c in NUMERIC:
                n_out = int((~s[c].between(o[c].min(), o[c].max())).sum())
                if n_out:
                    bad[f"{z}.{c}"] = n_out
        assert not bad, bad

    def test_boundary_mass_at_most_2pct(self, zstats):
        assert zstats["boundary_mass_pct"] <= 2.0, zstats["boundary_mass_pct"]


# ---------------------------------------------------------------------------
# New grade / rock / relationship criteria
# ---------------------------------------------------------------------------
class TestNewCriteria:
    def test_grade_gap_share_at_most_1pct(self, syn, clusters):
        share = (syn[G].gt(clusters["low_max"]) & syn[G].lt(clusters["high_min"])).mean() * 100
        assert share <= 1.0, share

    def test_grade_ks_at_most_0_122(self, orig, syn):
        ks = ks_2samp(orig[G], syn[G]).statistic
        assert ks <= 0.122, ks

    def test_grade_prospectivity_corr_within_0_10(self, orig, syn):
        o, s = orig[G].corr(orig[P]), syn[G].corr(syn[P])
        assert abs(s - o) <= 0.10, (round(o, 3), round(s, 3))

    def test_within_cluster_grade_iron_corr(self, syn, clusters):
        low = syn[G] <= clusters["split"]
        corrs = {k: syn.loc[m, G].corr(syn.loc[m, FE]) for k, m in (("low", low), ("high", ~low))}
        assert all(v <= -0.8 for v in corrs.values()), {k: round(v, 3) for k, v in corrs.items()}

    def test_rock_magnetic_means_within_3se(self, rstats):
        bad = {r: (v["orig_magnetic_mean"], v["syn_magnetic_mean"], v["magnetic_se"])
               for r, v in rstats["rocks"].items() if not v["magnetic_within_3se"]}
        assert not bad, bad

    def test_rock_prospectivity_means_within_3se(self, rstats):
        bad = {r: (v["orig_prospectivity_mean"], v["syn_prospectivity_mean"], v["prospectivity_se"])
               for r, v in rstats["rocks"].items() if not v["prospectivity_within_3se"]}
        assert not bad, bad

    def test_high_magnetic_group_corr_at_least_0_7(self, rstats):
        assert rstats["syn_corr_highmag_group_magnetic"] >= 0.7, rstats["syn_corr_highmag_group_magnetic"]


# ---------------------------------------------------------------------------
# Reproducibility, persistence, privacy, downstream
# ---------------------------------------------------------------------------
class TestReproducibilityAndCompatibility:
    def test_two_fits_identical(self, data, raw):
        pd.testing.assert_frame_equal(train_zone_hierarchical(data[1]).sample(num_rows=N), raw)

    def test_second_sample_differs_and_reset_restores(self, data):
        s = train_zone_hierarchical(data[1])
        first = s.sample(num_rows=N)
        assert not first.equals(s.sample(num_rows=N))
        s.reset_sampling()
        pd.testing.assert_frame_equal(s.sample(num_rows=N), first)

    def test_save_and_reload_reproduce_first_sample(self, data, raw, tmp_path):
        s = train_zone_hierarchical(data[1])
        path = tmp_path / "zh.pkl"
        s.save(path)
        loaded = ZoneConditionalSynthesizer.load(path)
        assert isinstance(loaded, ZoneHierarchicalSynthesizer)
        pd.testing.assert_frame_equal(loaded.sample(num_rows=N), raw)

    def test_schema_and_labels(self, orig, syn):
        assert list(syn.columns) == list(orig.columns)
        assert (syn["data_source"] == "SYNTHETIC").all() and syn["location_id"].is_unique

    def test_no_exact_copies(self, orig, syn):
        feat = [c for c in orig.columns if c not in ("location_id", "data_source", "generated_at", "simulation_seed")]
        o = set(map(tuple, orig[feat].round(3).astype(str).values))
        assert not any(tuple(r) in o for r in syn[feat].round(3).astype(str).values)

    def test_data_validation_agent_passes(self, syn):
        from agents import DataValidationAgent
        out = DataValidationAgent().run({"dataframe": syn}).outputs
        assert out["is_valid"] and out["quality_score"] == 100.0, out.get("validation_warnings")

    def test_geological_agent_full_ranking_matches(self, orig, syn):
        from agents import GeologicalAnalysisAgent
        rank = lambda d: [z["zone"] for z in GeologicalAnalysisAgent().run({"dataframe": d}).outputs["zone_ranking"]]
        assert rank(syn) == rank(orig)

    def test_strategy_registered(self):
        assert "zone_hierarchical" in STRATEGIES and "zone_hierarchical" in ZONE_STRATEGIES
