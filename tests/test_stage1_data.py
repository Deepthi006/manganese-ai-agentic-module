"""
tests/test_stage1_data.py
==========================
Unit tests for Stage 1 — Simulated Dataset.

Run with:
    python -m pytest tests/test_stage1_data.py -v
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

# Allow imports from project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_generation.simulate_dataset import (
    generate_dataset,
    run_quality_checks,
    GEOLOGICAL_ZONES,
    ZONE_GRADE_BIAS,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def sample_df():
    """Generate a small dataset once for all tests in this module."""
    return generate_dataset(n_records=200)


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------
class TestSchema:
    REQUIRED_COLUMNS = [
        "location_id",
        "geological_zone",
        "latitude",
        "longitude",
        "rock_type",
        "exploration_stage",
        "depth_to_ore_m",
        "iron_content_pct",
        "manganese_grade_pct",
        "magnetic_intensity_nT",
        "prospectivity_score",
        "estimated_tonnage_Mt",
        "resource_uncertainty_pct",
        "predicted_production_kt_yr",
        "expected_demand_kt_yr",
        "supply_risk_flag",
        "data_source",
        "generated_at",
        "simulation_seed",
    ]

    def test_all_required_columns_present(self, sample_df):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in sample_df.columns]
        assert missing == [], f"Missing columns: {missing}"

    def test_no_null_values(self, sample_df):
        nulls = sample_df.isnull().sum()
        assert nulls.sum() == 0, f"Null values found:\n{nulls[nulls > 0]}"

    def test_row_count(self, sample_df):
        assert len(sample_df) == 200, "Expected 200 records."

    def test_location_ids_unique(self, sample_df):
        assert sample_df["location_id"].is_unique, "location_id must be unique."


# ---------------------------------------------------------------------------
# Value range tests
# ---------------------------------------------------------------------------
class TestRanges:
    def test_manganese_grade_range(self, sample_df):
        col = sample_df["manganese_grade_pct"]
        assert col.between(5.0, 55.0).all(), (
            f"Mn grade out of range. Min={col.min():.2f}, Max={col.max():.2f}"
        )

    def test_iron_content_range(self, sample_df):
        col = sample_df["iron_content_pct"]
        assert col.between(2.0, 45.0).all(), (
            f"Fe content out of range. Min={col.min():.2f}, Max={col.max():.2f}"
        )

    def test_prospectivity_score_range(self, sample_df):
        col = sample_df["prospectivity_score"]
        assert col.between(0.0, 100.0).all(), (
            f"Prospectivity out of range. Min={col.min():.2f}, Max={col.max():.2f}"
        )

    def test_resource_uncertainty_range(self, sample_df):
        col = sample_df["resource_uncertainty_pct"]
        assert col.between(0.0, 100.0).all(), (
            f"Uncertainty out of range. Min={col.min():.2f}, Max={col.max():.2f}"
        )

    def test_coordinates_in_india(self, sample_df):
        assert sample_df["latitude"].between(8.0, 36.0).all(), "Latitude outside India."
        assert sample_df["longitude"].between(68.0, 98.0).all(), "Longitude outside India."

    def test_positive_tonnage(self, sample_df):
        assert (sample_df["estimated_tonnage_Mt"] > 0).all(), "Tonnage must be positive."

    def test_positive_production(self, sample_df):
        assert (sample_df["predicted_production_kt_yr"] > 0).all(), "Production must be positive."

    def test_supply_risk_flag_binary(self, sample_df):
        valid = {0, 1}
        actual = set(sample_df["supply_risk_flag"].unique())
        assert actual.issubset(valid), f"supply_risk_flag has invalid values: {actual - valid}"

    def test_magnetic_intensity_positive(self, sample_df):
        assert (sample_df["magnetic_intensity_nT"] > 0).all(), "Magnetic intensity must be positive."


# ---------------------------------------------------------------------------
# Geological consistency tests
# ---------------------------------------------------------------------------
class TestGeologicalConsistency:
    def test_geological_zones_valid(self, sample_df):
        valid_zones = set(GEOLOGICAL_ZONES.keys())
        actual_zones = set(sample_df["geological_zone"].unique())
        assert actual_zones.issubset(valid_zones), (
            f"Unexpected zone values: {actual_zones - valid_zones}"
        )

    def test_coordinates_within_zone_bounding_box(self, sample_df):
        """Each record's lat/lon must lie within its zone's declared bounding box."""
        for _, row in sample_df.iterrows():
            zone = row["geological_zone"]
            lat_range = GEOLOGICAL_ZONES[zone]["lat_range"]
            lon_range = GEOLOGICAL_ZONES[zone]["lon_range"]
            assert lat_range[0] <= row["latitude"] <= lat_range[1], (
                f"Latitude {row['latitude']} out of zone {zone} bounds {lat_range}."
            )
            assert lon_range[0] <= row["longitude"] <= lon_range[1], (
                f"Longitude {row['longitude']} out of zone {zone} bounds {lon_range}."
            )

    def test_supply_risk_logic(self, sample_df):
        """supply_risk_flag must equal 1 exactly when demand > production."""
        expected = (
            sample_df["expected_demand_kt_yr"] > sample_df["predicted_production_kt_yr"]
        ).astype(int)
        mismatches = (sample_df["supply_risk_flag"] != expected).sum()
        assert mismatches == 0, f"{mismatches} records have incorrect supply_risk_flag."

    def test_bastar_craton_higher_grade_tendency(self, sample_df):
        """Bastar Craton should have significantly higher median Mn grade than Vizag Shelf."""
        bastar = sample_df.loc[sample_df["geological_zone"] == "Bastar_Craton", "manganese_grade_pct"]
        vizag = sample_df.loc[sample_df["geological_zone"] == "Vizag_Shelf", "manganese_grade_pct"]
        if len(bastar) > 5 and len(vizag) > 5:
            assert bastar.median() > vizag.median(), (
                f"Expected Bastar median ({bastar.median():.2f}) > Vizag median ({vizag.median():.2f})."
            )


# ---------------------------------------------------------------------------
# Metadata tests
# ---------------------------------------------------------------------------
class TestMetadata:
    def test_data_source_label(self, sample_df):
        assert (sample_df["data_source"] == "SIMULATED").all(), (
            "All records must be labelled data_source='SIMULATED'."
        )

    def test_simulation_seed_constant(self, sample_df):
        assert (sample_df["simulation_seed"] == 42).all(), "Seed must be 42 for all records."

    def test_generated_at_format(self, sample_df):
        """Check ISO-8601 format: YYYY-MM-DDTHH:MM:SSZ"""
        import re
        pattern = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"
        assert sample_df["generated_at"].str.match(pattern).all(), (
            "generated_at must be ISO-8601 formatted."
        )


# ---------------------------------------------------------------------------
# Quality check runner
# ---------------------------------------------------------------------------
class TestQualityCheckFunction:
    def test_all_quality_checks_pass(self, sample_df):
        checks = run_quality_checks(sample_df)
        failed = {k: v for k, v in checks.items() if not v}
        assert not failed, f"Quality checks failed: {list(failed.keys())}"

    def test_quality_check_keys(self, sample_df):
        checks = run_quality_checks(sample_df)
        expected_keys = {
            "no_null_values",
            "mn_grade_valid_range",
            "iron_content_valid_range",
            "prospectivity_valid_range",
            "uncertainty_valid_range",
            "all_records_labelled_simulated",
            "positive_tonnage",
            "latitude_in_india",
            "longitude_in_india",
        }
        assert expected_keys.issubset(set(checks.keys())), (
            f"Missing quality check keys: {expected_keys - set(checks.keys())}"
        )


# ---------------------------------------------------------------------------
# Statistical distribution tests
# ---------------------------------------------------------------------------
class TestStatisticalProperties:
    def test_mn_grade_mean_in_range(self, sample_df):
        mean = sample_df["manganese_grade_pct"].mean()
        assert 15.0 < mean < 40.0, f"Mn grade mean {mean:.2f} outside expected window."

    def test_prospectivity_score_std(self, sample_df):
        std = sample_df["prospectivity_score"].std()
        assert std > 5.0, f"Prospectivity std ({std:.2f}) suspiciously low — distribution may be degenerate."

    def test_zone_proportions_approximate(self, sample_df):
        """Bastar Craton should have ~30 ± 10 % of records."""
        bastar_pct = (sample_df["geological_zone"] == "Bastar_Craton").mean() * 100
        assert 15.0 < bastar_pct < 50.0, (
            f"Bastar Craton proportion {bastar_pct:.1f}% outside expected 15–50 % window."
        )
