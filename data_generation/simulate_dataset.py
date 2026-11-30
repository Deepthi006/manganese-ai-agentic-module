"""
simulate_dataset.py
====================
Stage 1 — Simulated Manganese Geological Dataset Generator

Generates a reproducible, labelled-as-simulated seed dataset of manganese
exploration drill-hole / survey locations.

DISCLAIMER: All records produced by this script are ARTIFICIALLY GENERATED
for academic and demonstration purposes only. They do not represent real
geological surveys, verified mineral deposits, or mining claims.

Usage:
    python data_generation/simulate_dataset.py
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime

import numpy as np
import pandas as pd
from scipy.stats import truncnorm

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------
RANDOM_SEED = 42
rng = np.random.default_rng(RANDOM_SEED)

# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "simulated"
DATA_DIR.mkdir(parents=True, exist_ok=True)

METADATA_PATH = DATA_DIR / "dataset_metadata.json"
CSV_PATH = DATA_DIR / "manganese_simulated_dataset.csv"


# ---------------------------------------------------------------------------
# Helper: truncated normal sampler
# ---------------------------------------------------------------------------
def truncated_normal(mean: float, std: float, low: float, high: float, size: int) -> np.ndarray:
    """Return samples from a truncated normal distribution (vectorised)."""
    a = (low - mean) / std
    b = (high - mean) / std
    return truncnorm.rvs(a, b, loc=mean, scale=std, size=size,
                         random_state=RANDOM_SEED)


# ---------------------------------------------------------------------------
# Geological zone definitions
# ---------------------------------------------------------------------------
GEOLOGICAL_ZONES = {
    "Bastar_Craton":       {"lat_range": (18.0, 22.0), "lon_range": (80.0, 84.0), "weight": 0.30},
    "Eastern_Ghats_Belt":  {"lat_range": (12.0, 20.0), "lon_range": (78.0, 84.0), "weight": 0.25},
    "Dhalbhum_Formation":  {"lat_range": (22.0, 24.0), "lon_range": (85.0, 87.5), "weight": 0.20},
    "Chindwara_Belt":      {"lat_range": (21.5, 23.0), "lon_range": (78.0, 80.0), "weight": 0.15},
    "Vizag_Shelf":         {"lat_range": (17.0, 19.0), "lon_range": (83.0, 86.0), "weight": 0.10},
}

ROCK_TYPES = [
    "Banded Iron Formation (BIF)",
    "Laterite",
    "Ferruginous Quartzite",
    "Gondite",
    "Phyllite with Mn-oxide",
    "Metasediment",
    "Gneiss",
]

EXPLORATION_STAGES = ["Greenfield", "Prospect", "Scout Drilling", "Advanced Drilling", "Pre-feasibility"]

# Probabilities of a high-grade zone per geological zone (used to shape Mn grade)
ZONE_GRADE_BIAS = {
    "Bastar_Craton": 0.70,
    "Eastern_Ghats_Belt": 0.60,
    "Dhalbhum_Formation": 0.55,
    "Chindwara_Belt": 0.45,
    "Vizag_Shelf": 0.35,
}


# ---------------------------------------------------------------------------
# Core generation function
# ---------------------------------------------------------------------------
def generate_dataset(n_records: int = 500) -> pd.DataFrame:
    """
    Generate *n_records* simulated manganese exploration records.

    Each record represents one exploration survey point / drill-hole composite.
    All values are drawn from geologically informed statistical distributions.

    Parameters
    ----------
    n_records : int
        Number of records to generate. Default 500.

    Returns
    -------
    pd.DataFrame
        Fully populated simulated dataset with metadata columns.
    """
    logger.info("Generating %d simulated records (seed=%d) …", n_records, RANDOM_SEED)

    # -----------------------------------------------------------------------
    # 1. Assign geological zones proportionally
    # -----------------------------------------------------------------------
    zone_names = list(GEOLOGICAL_ZONES.keys())
    zone_weights = [GEOLOGICAL_ZONES[z]["weight"] for z in zone_names]
    zone_assignments = rng.choice(zone_names, size=n_records, p=zone_weights)

    # -----------------------------------------------------------------------
    # 2. Location identifiers
    # -----------------------------------------------------------------------
    location_ids = [f"MN-LOC-{str(i+1).zfill(4)}" for i in range(n_records)]

    # -----------------------------------------------------------------------
    # 3. Coordinates — sampled within each zone's bounding box
    # -----------------------------------------------------------------------
    latitudes = np.array([
        rng.uniform(*GEOLOGICAL_ZONES[z]["lat_range"])
        for z in zone_assignments
    ])
    longitudes = np.array([
        rng.uniform(*GEOLOGICAL_ZONES[z]["lon_range"])
        for z in zone_assignments
    ])

    # -----------------------------------------------------------------------
    # 4. Rock type and exploration stage
    # -----------------------------------------------------------------------
    rock_types = rng.choice(ROCK_TYPES, size=n_records,
                            p=[0.30, 0.20, 0.15, 0.15, 0.10, 0.06, 0.04])
    exploration_stages = rng.choice(EXPLORATION_STAGES, size=n_records,
                                     p=[0.30, 0.25, 0.20, 0.15, 0.10])

    # -----------------------------------------------------------------------
    # 5. Iron content (%) — negatively correlated with high Mn grade
    # -----------------------------------------------------------------------
    iron_content = truncated_normal(mean=18.0, std=8.0, low=2.0, high=45.0, size=n_records)

    # -----------------------------------------------------------------------
    # 6. Manganese grade (%) — influenced by zone bias
    # -----------------------------------------------------------------------
    mn_grades = []
    for i, zone in enumerate(zone_assignments):
        bias = ZONE_GRADE_BIAS[zone]
        # High-grade zones: mean 32 %, low-grade: mean 18 %
        if rng.random() < bias:
            grade = truncated_normal(32.0, 8.0, 15.0, 55.0, 1)[0]
        else:
            grade = truncated_normal(18.0, 6.0, 5.0, 30.0, 1)[0]
        # Slight negative correlation with iron
        grade -= 0.15 * (iron_content[i] - 18.0)
        grade = np.clip(grade, 5.0, 55.0)
        mn_grades.append(grade)
    mn_grades = np.array(mn_grades)

    # -----------------------------------------------------------------------
    # 7. Magnetic intensity (nT) — elevated near BIF and Gondite deposits
    # -----------------------------------------------------------------------
    is_magnetic_rock = np.isin(rock_types, ["Banded Iron Formation (BIF)", "Gondite"])
    magnetic_intensity = np.where(
        is_magnetic_rock,
        rng.normal(loc=350.0, scale=90.0, size=n_records),
        rng.normal(loc=150.0, scale=60.0, size=n_records),
    )
    magnetic_intensity = np.clip(magnetic_intensity, 20.0, 700.0)

    # -----------------------------------------------------------------------
    # 8. Prospectivity score (0–100) — composite of Mn grade, magnetic intensity
    #    and zone richness; computed deterministically and then jittered.
    # -----------------------------------------------------------------------
    mn_norm = (mn_grades - 5.0) / (55.0 - 5.0)          # 0–1
    mag_norm = (magnetic_intensity - 20.0) / (680.0)      # 0–1
    zone_bias_arr = np.array([ZONE_GRADE_BIAS[z] for z in zone_assignments])
    prospectivity_raw = (0.50 * mn_norm + 0.30 * mag_norm + 0.20 * zone_bias_arr) * 100.0
    prospectivity_jitter = rng.normal(loc=0, scale=4.0, size=n_records)
    prospectivity_score = np.clip(prospectivity_raw + prospectivity_jitter, 0.0, 100.0)

    # -----------------------------------------------------------------------
    # 9. Estimated ore tonnage (million tonnes) — log-normal, scaled by grade
    # -----------------------------------------------------------------------
    tonnage_base = rng.lognormal(mean=1.5, sigma=1.0, size=n_records)   # Mt
    tonnage_grade_factor = 1.0 + 0.03 * (mn_grades - 25.0)
    estimated_tonnage = np.clip(tonnage_base * tonnage_grade_factor, 0.01, 500.0)

    # -----------------------------------------------------------------------
    # 10. Resource uncertainty (%) — higher for early-stage exploration
    # -----------------------------------------------------------------------
    stage_uncertainty = {
        "Greenfield": rng.uniform(50, 80, n_records),
        "Prospect": rng.uniform(35, 60, n_records),
        "Scout Drilling": rng.uniform(20, 45, n_records),
        "Advanced Drilling": rng.uniform(10, 25, n_records),
        "Pre-feasibility": rng.uniform(5, 15, n_records),
    }
    resource_uncertainty = np.array([
        stage_uncertainty[stage][i] for i, stage in enumerate(exploration_stages)
    ])

    # -----------------------------------------------------------------------
    # 11. Predicted production (kt/year) — fraction of tonnage over mine-life
    # -----------------------------------------------------------------------
    mine_life_years = rng.uniform(10, 25, n_records)
    recovery_rate = rng.uniform(0.65, 0.92, n_records)       # metallurgical recovery
    predicted_production = (estimated_tonnage * 1_000 * recovery_rate) / mine_life_years  # kt/yr
    predicted_production = np.clip(predicted_production, 0.1, 5_000.0)

    # -----------------------------------------------------------------------
    # 12. Expected demand (kt/year) — regional demand proxy; independent signal
    # -----------------------------------------------------------------------
    # Demand varies by longitude band (east-coast ports → higher demand proxy)
    demand_base = rng.lognormal(mean=5.5, sigma=0.8, size=n_records)   # kt/yr
    demand_lon_factor = 1.0 + 0.01 * (longitudes - 80.0)
    expected_demand = np.clip(demand_base * demand_lon_factor, 50.0, 3_000.0)

    # -----------------------------------------------------------------------
    # 13. Supply risk flag — simple rule: if demand > predicted_production
    # -----------------------------------------------------------------------
    supply_risk_flag = (expected_demand > predicted_production).astype(int)

    # -----------------------------------------------------------------------
    # 14. Depth to ore (m) — shallow deposits are cheaper to mine
    # -----------------------------------------------------------------------
    depth_to_ore = truncated_normal(mean=60.0, std=40.0, low=5.0, high=250.0, size=n_records)

    # -----------------------------------------------------------------------
    # 15. Assemble DataFrame
    # -----------------------------------------------------------------------
    df = pd.DataFrame({
        # Identifiers
        "location_id":         location_ids,
        "geological_zone":     zone_assignments,
        "latitude":            latitudes.round(6),
        "longitude":           longitudes.round(6),
        # Geological attributes
        "rock_type":           rock_types,
        "exploration_stage":   exploration_stages,
        "depth_to_ore_m":      depth_to_ore.round(2),
        "iron_content_pct":    iron_content.round(3),
        "manganese_grade_pct": mn_grades.round(3),
        "magnetic_intensity_nT": magnetic_intensity.round(2),
        # Assessment scores
        "prospectivity_score": prospectivity_score.round(3),
        "estimated_tonnage_Mt": estimated_tonnage.round(4),
        "resource_uncertainty_pct": resource_uncertainty.round(2),
        # Production and demand
        "predicted_production_kt_yr": predicted_production.round(3),
        "expected_demand_kt_yr":      expected_demand.round(3),
        "supply_risk_flag":           supply_risk_flag,
        # Metadata
        "data_source":   "SIMULATED",
        "generated_at":  datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "simulation_seed": RANDOM_SEED,
    })

    logger.info("Dataset shape: %s", df.shape)
    return df


# ---------------------------------------------------------------------------
# Quality checks
# ---------------------------------------------------------------------------
def run_quality_checks(df: pd.DataFrame) -> dict:
    """
    Perform basic sanity checks on the generated dataset.

    Returns a dict of check_name → passed (bool).
    """
    checks = {}

    # No nulls
    checks["no_null_values"] = df.isnull().sum().sum() == 0

    # Mn grade within valid geological range
    checks["mn_grade_valid_range"] = (
        df["manganese_grade_pct"].between(5.0, 55.0).all()
    )

    # Iron content within valid range
    checks["iron_content_valid_range"] = (
        df["iron_content_pct"].between(2.0, 45.0).all()
    )

    # Prospectivity in 0–100
    checks["prospectivity_valid_range"] = (
        df["prospectivity_score"].between(0.0, 100.0).all()
    )

    # Uncertainty in 0–100
    checks["uncertainty_valid_range"] = (
        df["resource_uncertainty_pct"].between(0.0, 100.0).all()
    )

    # All records labelled as SIMULATED
    checks["all_records_labelled_simulated"] = (
        (df["data_source"] == "SIMULATED").all()
    )

    # Positive tonnage
    checks["positive_tonnage"] = (df["estimated_tonnage_Mt"] > 0).all()

    # Coordinate sanity (India bounding box)
    checks["latitude_in_india"] = df["latitude"].between(8.0, 36.0).all()
    checks["longitude_in_india"] = df["longitude"].between(68.0, 98.0).all()

    return checks


# ---------------------------------------------------------------------------
# Descriptive statistics summary
# ---------------------------------------------------------------------------
def print_summary(df: pd.DataFrame) -> None:
    numeric_cols = [
        "manganese_grade_pct", "iron_content_pct", "prospectivity_score",
        "estimated_tonnage_Mt", "resource_uncertainty_pct",
        "predicted_production_kt_yr", "expected_demand_kt_yr",
        "magnetic_intensity_nT", "depth_to_ore_m",
    ]
    logger.info("\n%s", "=" * 65)
    logger.info("DESCRIPTIVE STATISTICS (simulated dataset)")
    logger.info("%s", "=" * 65)
    print(df[numeric_cols].describe().round(3).to_string())
    print()
    logger.info("Geological zone distribution:")
    print(df["geological_zone"].value_counts().to_string())
    print()
    logger.info("Exploration stage distribution:")
    print(df["exploration_stage"].value_counts().to_string())
    print()
    logger.info("Supply risk flag distribution:")
    print(df["supply_risk_flag"].value_counts().to_string())


# ---------------------------------------------------------------------------
# Save artefacts
# ---------------------------------------------------------------------------
def save_artefacts(df: pd.DataFrame, checks: dict) -> None:
    # CSV
    df.to_csv(CSV_PATH, index=False)
    logger.info("Dataset saved → %s", CSV_PATH)

    # Metadata JSON
    metadata = {
        "project": "Multimodal AI-Based Manganese Exploration",
        "module":  "Agentic AI & Generative AI",
        "stage":   "Stage 1 — Simulated Dataset",
        "disclaimer": (
            "ALL RECORDS ARE ARTIFICIALLY GENERATED for academic and "
            "demonstration purposes only. They do NOT represent real geological "
            "surveys, verified mineral deposits, or mining claims."
        ),
        "generation_timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "random_seed":    RANDOM_SEED,
        "total_records":  len(df),
        "columns":        list(df.columns),
        "geological_zones": list(GEOLOGICAL_ZONES.keys()),
        "quality_checks": {k: ("PASSED" if v else "FAILED") for k, v in checks.items()},
    }
    with open(METADATA_PATH, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    logger.info("Metadata saved → %s", METADATA_PATH)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main(n_records: int = 500) -> pd.DataFrame:
    logger.info("=" * 65)
    logger.info("STAGE 1 — Simulated Manganese Geological Dataset")
    logger.info("=" * 65)
    logger.info("DISCLAIMER: Output is SIMULATED DATA for academic use only.")
    logger.info("=" * 65)

    df = generate_dataset(n_records=n_records)

    # Quality checks
    checks = run_quality_checks(df)
    all_passed = all(checks.values())
    for name, passed in checks.items():
        status = "✅ PASSED" if passed else "❌ FAILED"
        logger.info("  Quality check [%s]: %s", name, status)

    if not all_passed:
        logger.error("One or more quality checks FAILED. Review the output.")
        sys.exit(1)

    logger.info("All quality checks PASSED.")

    print_summary(df)
    save_artefacts(df, checks)

    logger.info("Stage 1 complete.")
    return df


if __name__ == "__main__":
    main(n_records=500)
