"""
tests/test_stage2_zone_conditional.py
======================================
Stage 2 — Zone-conditional GaussianCopula tests (approved acceptance criteria).

Criteria (approved, not to be relaxed):
  - zone counts equal the largest-remainder quotas (exact original counts for 500 rows)
  - each zone's mean Mn grade within 3 standard errors of the original zone mean
  - Bastar_Craton highest; {Chindwara_Belt, Vizag_Shelf} bottom two;
    {Eastern_Ghats_Belt, Dhalbhum_Formation} middle two; Spearman of zone means >= 0.8
  - per-zone high-cluster share (grade > 24 %) within ±0.12 of the original
  - 100 % of coordinates inside the Stage 1 zone bounding boxes; all numeric values
    inside each zone's observed range
  - boundary mass (rows within 0.2 pp of the original zone min/max grade) <= 2 %
  - deterministic: two fits identical; a reloaded model reproduces the first sample
  - no exact copies of original rows
  - downstream: Data Validation Agent passes; Geological Agent top zone matches

Requires SDV (run in the mn-stage2 environment); skipped automatically otherwise.
Generation here is in memory — no project files are written.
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

from generative_ai.quality_evaluation import compare_zone_statistics
from generative_ai.synthetic_generator import (
    STRATEGIES, ZONE_STRATEGIES, SYNTHETIC_CSV, METADATA_PATH, generate_synthetic_dataset, load_and_preprocess,
    postprocess_synthetic, train_zone_conditional,
)
from generative_ai.zone_conditional import ZoneConditionalSynthesizer, allocate_quotas

G, Z = "manganese_grade_pct", "geological_zone"
N = 500
SPLIT = 24.0
NUMERIC = ["latitude", "longitude", "depth_to_ore_m", "iron_content_pct", "manganese_grade_pct",
           "magnetic_intensity_nT", "prospectivity_score", "estimated_tonnage_Mt",
           "resource_uncertainty_pct", "predicted_production_kt_yr", "expected_demand_kt_yr"]


@pytest.fixture(scope="module")
def data():
    return load_and_preprocess()          # (original_df, train_df)


@pytest.fixture(scope="module")
def fitted(data):
    return train_zone_conditional(data[1])


@pytest.fixture(scope="module")
def raw(fitted):
    fitted.reset_sampling()
    return fitted.sample(num_rows=N)


@pytest.fixture(scope="module")
def syn(raw):
    return postprocess_synthetic(raw, n_records=N)


@pytest.fixture(scope="module")
def orig(data):
    return data[0]


@pytest.fixture(scope="module")
def zstats(orig, syn):
    return compare_zone_statistics(orig, syn)


def _zone_means(df):
    return df.groupby(Z)[G].mean()


# ---------------------------------------------------------------------------
# Quotas
# ---------------------------------------------------------------------------
class TestQuotas:
    def test_allocate_500_equals_original_counts(self, orig):
        counts = orig[Z].value_counts().to_dict()
        assert allocate_quotas(counts, N) == {z: counts[z] for z in sorted(counts)}

    @pytest.mark.parametrize("n", [1, 37, 100, 999])
    def test_allocate_other_sizes_sum_and_proportional(self, orig, n):
        counts = orig[Z].value_counts().to_dict()
        q = allocate_quotas(counts, n)
        assert sum(q.values()) == n
        for z, c in counts.items():
            assert abs(q[z] - n * c / sum(counts.values())) < 1.0

    def test_allocate_deterministic_tie_break(self):
        assert allocate_quotas({"B": 1, "A": 1}, 1) == {"A": 1, "B": 0}

    def test_sampled_zone_counts_exact(self, syn, orig):
        assert syn[Z].value_counts().to_dict() == orig[Z].value_counts().to_dict()

    def test_sampled_zone_counts_for_100_rows(self, data, orig):
        s = train_zone_conditional(data[1]).sample(num_rows=100)
        assert s[Z].value_counts().to_dict() == {
            k: v for k, v in allocate_quotas(orig[Z].value_counts().to_dict(), 100).items() if v}


# ---------------------------------------------------------------------------
# Zone-level Mn grade
# ---------------------------------------------------------------------------
class TestZoneGrade:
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
        assert set(_zone_means(syn).nsmallest(2).index) == {"Chindwara_Belt", "Vizag_Shelf"}, \
            _zone_means(syn).round(2).to_dict()

    def test_middle_two_zones(self, syn):
        order = _zone_means(syn).sort_values(ascending=False).index.tolist()
        assert set(order[1:3]) == {"Eastern_Ghats_Belt", "Dhalbhum_Formation"}, order

    def test_zone_rank_spearman_at_least_0_8(self, orig, syn):
        rho = _zone_means(orig).rank().corr(_zone_means(syn).rank())
        assert rho >= 0.8, rho

    def test_high_cluster_share_within_0_12(self, orig, syn):
        o = orig.groupby(Z)[G].apply(lambda x: (x > SPLIT).mean())
        s = syn.groupby(Z)[G].apply(lambda x: (x > SPLIT).mean())
        diff = (s - o).abs()
        assert (diff <= 0.12).all(), diff.round(3).to_dict()

    def test_both_grade_clusters_present_in_every_zone(self, syn):
        for z, grp in syn.groupby(Z):
            assert (grp[G] <= SPLIT).any() and (grp[G] > SPLIT).any(), z


# ---------------------------------------------------------------------------
# Ranges, geography and boundary behaviour
# ---------------------------------------------------------------------------
class TestRanges:
    def test_coordinates_inside_stage1_bounding_boxes(self, syn):
        from data_generation.simulate_dataset import GEOLOGICAL_ZONES
        lat_ok = syn.apply(lambda r: GEOLOGICAL_ZONES[r[Z]]["lat_range"][0] <= r.latitude
                           <= GEOLOGICAL_ZONES[r[Z]]["lat_range"][1], axis=1)
        lon_ok = syn.apply(lambda r: GEOLOGICAL_ZONES[r[Z]]["lon_range"][0] <= r.longitude
                           <= GEOLOGICAL_ZONES[r[Z]]["lon_range"][1], axis=1)
        assert (lat_ok & lon_ok).all(), f"{(~(lat_ok & lon_ok)).sum()} rows outside their zone box"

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
# Reproducibility and persistence
# ---------------------------------------------------------------------------
class TestReproducibility:
    def test_two_fits_identical(self, data, raw):
        again = train_zone_conditional(data[1]).sample(num_rows=N)
        pd.testing.assert_frame_equal(again, raw)

    def test_second_sample_differs_and_reset_restores(self, data, raw):
        s = train_zone_conditional(data[1])
        first = s.sample(num_rows=N)
        second = s.sample(num_rows=N)
        assert not first.equals(second)
        s.reset_sampling()
        pd.testing.assert_frame_equal(s.sample(num_rows=N), first)

    def test_save_and_reload_reproduce_first_sample(self, data, raw, tmp_path):
        s = train_zone_conditional(data[1])
        path = tmp_path / "zone_model.pkl"
        s.save(path)
        loaded = ZoneConditionalSynthesizer.load(path)
        assert isinstance(loaded, ZoneConditionalSynthesizer)
        pd.testing.assert_frame_equal(loaded.sample(num_rows=N), raw)

    def test_load_rejects_wrong_object(self, tmp_path):
        import cloudpickle
        p = tmp_path / "other.pkl"
        p.write_bytes(cloudpickle.dumps({"not": "a model"}))
        with pytest.raises(TypeError):
            ZoneConditionalSynthesizer.load(p)


# ---------------------------------------------------------------------------
# Schema, privacy, downstream compatibility
# ---------------------------------------------------------------------------
class TestCompatibility:
    def test_schema_matches_original(self, orig, syn):
        assert list(syn.columns) == list(orig.columns)
        assert (syn["data_source"] == "SYNTHETIC").all()
        assert syn["location_id"].str.match(r"^SYN-LOC-\d{4}$").all() and syn["location_id"].is_unique

    def test_no_exact_copies_of_original_rows(self, orig, syn):
        feat = [c for c in orig.columns if c not in ("location_id", "data_source", "generated_at", "simulation_seed")]
        o = set(map(tuple, orig[feat].round(3).astype(str).values))
        assert not any(tuple(r) in o for r in syn[feat].round(3).astype(str).values)

    def test_data_validation_agent_passes(self, syn):
        from agents import DataValidationAgent
        out = DataValidationAgent().run({"dataframe": syn}).outputs
        assert out["is_valid"] and out["quality_score"] == 100.0, out.get("validation_warnings")

    def test_geological_agent_top_zone_matches(self, orig, syn):
        from agents import GeologicalAnalysisAgent
        top = lambda d: GeologicalAnalysisAgent().run({"dataframe": d}).outputs["zone_ranking"][0]["zone"]
        assert top(syn) == top(orig)

    def test_single_strategy_still_available(self):
        assert {"zone_conditional", "single"} <= set(STRATEGIES)

    def test_unknown_strategy_rejected_before_any_work(self):
        with pytest.raises(ValueError):
            generate_synthetic_dataset(strategy="not_a_strategy")


# ---------------------------------------------------------------------------
# Saved output (after running data_generator.py with the zone_conditional strategy)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def saved():
    if not SYNTHETIC_CSV.exists() or not METADATA_PATH.exists():
        pytest.skip("Synthetic output not generated yet.")
    meta = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    if meta.get("strategy") not in ZONE_STRATEGIES:
        pytest.skip(f"Saved output was generated with strategy={meta.get('strategy')!r}.")
    return pd.read_csv(SYNTHETIC_CSV), meta


class TestSavedZoneOutput:
    def test_saved_strategy_metadata_consistent(self, saved):
        _, meta = saved
        assert meta["strategy"] in ZONE_STRATEGIES
        assert meta["synthesizer"] == STRATEGIES[meta["strategy"]]
        if meta["strategy"] == "zone_hierarchical":
            assert "hierarchical_level1" in meta

    def test_saved_metadata_records_zone_quotas(self, saved, orig):
        _, meta = saved
        assert meta["zone_quotas"] == {z: c for z, c in sorted(orig[Z].value_counts().to_dict().items())}
        assert all(0 < s["acceptance_rate"] <= 1 for s in meta["zone_sampling_stats"].values())

    def test_saved_csv_zone_counts_and_top_zone(self, saved, orig):
        df, _ = saved
        assert df[Z].value_counts().to_dict() == orig[Z].value_counts().to_dict()
        assert _zone_means(df).idxmax() == "Bastar_Craton"
