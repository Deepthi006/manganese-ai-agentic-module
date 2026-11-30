"""
generative_ai/synthetic_generator.py
======================================
Stage 2 — Synthetic Geological Data Generation Pipeline

Implements SDV-based synthetic tabular data generation for manganese
exploration records.

SYNTHESIZER SELECTION RATIONALE
---------------------------------
Two SDV synthesizers are evaluated:

1. GaussianCopulaSynthesizer (PRIMARY, default)
   - Fits a multivariate Gaussian copula to the marginal distributions.
   - Works reliably with as few as 100–500 rows.
   - Fast training (< 5 seconds for 500 rows).
   - Chosen as the primary synthesizer for this dataset because
     500 simulated records are at the lower boundary for CTGAN training.
   - Produces good statistical fidelity without risk of mode collapse.

2. CTGANSynthesizer (SECONDARY, optional)
   - Conditional Tabular GAN; requires deep learning training.
   - Works better with 1 000+ training records.
   - With only 500 records it can still produce plausible data but may
     overfit or exhibit mode collapse on minority categories.
   - Included for academic comparison; controlled via use_ctgan flag.
   - Training time: ~2–5 minutes for 500 rows × 300 epochs.

DISCLAIMER
-----------
All synthetic records are labelled data_source='SYNTHETIC'.
They are generated from SIMULATED seed data, not real geological field
measurements. No synthetic record should be treated as a real geological
observation or used to make mining investment decisions.

Usage:
    python generative_ai/synthetic_generator.py
"""

import logging
import sys
import json
import pathlib
from datetime import datetime

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent


def _project_relative(path) -> str:
    """Portable POSIX path relative to the project root (absolute only if outside it)."""
    try:
        return pathlib.Path(path).resolve().relative_to(BASE_DIR).as_posix()
    except (ValueError, OSError):
        return str(path)
SIMULATED_CSV  = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"
SYNTHETIC_DIR  = BASE_DIR / "data" / "synthetic"
SYNTHETIC_CSV  = SYNTHETIC_DIR / "manganese_synthetic_dataset.csv"
METADATA_PATH  = SYNTHETIC_DIR / "synthetic_metadata.json"
MODEL_PATH     = SYNTHETIC_DIR / "synthesizer_model.pkl"

SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_SEED = 42

# Columns that are identifiers or metadata — excluded from SDV training
EXCLUDE_COLS = ["location_id", "data_source", "generated_at", "simulation_seed"]

# Categorical features for SDV metadata
CATEGORICAL_COLS = ["geological_zone", "rock_type", "exploration_stage", "supply_risk_flag"]

# Numerical feature ranges for post-generation clipping
CLIP_RULES = {
    "latitude":                   (8.0,   36.0),
    "longitude":                  (68.0,  98.0),
    "depth_to_ore_m":             (1.0,  300.0),
    "iron_content_pct":           (0.5,   50.0),
    "manganese_grade_pct":        (1.0,   60.0),
    "magnetic_intensity_nT":      (5.0,  750.0),
    "prospectivity_score":        (0.0,  100.0),
    "estimated_tonnage_Mt":       (0.01, 600.0),
    "resource_uncertainty_pct":   (0.0,  100.0),
    "predicted_production_kt_yr": (0.01, 6000.0),
    "expected_demand_kt_yr":      (10.0, 4000.0),
}

# Valid category sets for post-generation correction
VALID_CATEGORIES = {
    "geological_zone":  {
        "Bastar_Craton", "Eastern_Ghats_Belt", "Dhalbhum_Formation",
        "Chindwara_Belt", "Vizag_Shelf"
    },
    "rock_type": {
        "Banded Iron Formation (BIF)", "Laterite", "Ferruginous Quartzite",
        "Gondite", "Phyllite with Mn-oxide", "Metasediment", "Gneiss"
    },
    "exploration_stage": {
        "Greenfield", "Prospect", "Scout Drilling",
        "Advanced Drilling", "Pre-feasibility"
    },
}


def sdv_sampling_seed():
    """
    Return the seed SDV actually uses for the first sample() after fit()
    (sdv.single_table.base.FIXED_RNG_SEED), or None if SDV is unavailable.
    """
    try:
        from sdv.single_table.base import FIXED_RNG_SEED
        return FIXED_RNG_SEED
    except ImportError:
        return None


# ---------------------------------------------------------------------------
# Data loading and preprocessing
# ---------------------------------------------------------------------------
def load_and_preprocess(csv_path: pathlib.Path = SIMULATED_CSV) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Load the simulated dataset and prepare training data for the synthesizer.

    Preprocessing decisions:
    - Remove identifier and metadata columns (location_id, data_source,
      generated_at, simulation_seed) — these are bookkeeping fields that
      should not be learned by the synthesizer.
    - Cast supply_risk_flag to str so SDV treats it as categorical.
    - Return both the full original DF and the training subset.

    Returns
    -------
    original_df : pd.DataFrame
        Full 500-row simulated dataset with all 19 columns.
    train_df : pd.DataFrame
        Training-ready subset with 15 feature columns only.
    """
    logger.info("Loading simulated dataset from: %s", csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Simulated dataset not found: {csv_path}")

    original_df = pd.read_csv(csv_path)
    logger.info("Loaded %d rows × %d cols", *original_df.shape)

    # Basic sanity checks
    nulls = original_df.isnull().sum().sum()
    dups  = original_df.duplicated().sum()
    logger.info("Null cells: %d | Duplicate rows: %d", nulls, dups)
    if nulls > 0:
        logger.warning("Null values detected — dropping rows with nulls before training.")
        original_df = original_df.dropna()
    if dups > 0:
        logger.warning("Duplicate rows detected — dropping duplicates before training.")
        original_df = original_df.drop_duplicates()

    # Build training subset (remove metadata/ID columns)
    train_df = original_df.drop(columns=EXCLUDE_COLS, errors="ignore").copy()

    # Cast supply_risk_flag to string so SDV treats it as categorical
    if "supply_risk_flag" in train_df.columns:
        train_df["supply_risk_flag"] = train_df["supply_risk_flag"].astype(str)

    logger.info("Training subset shape: %s | Columns: %s", train_df.shape, list(train_df.columns))
    return original_df, train_df


# ---------------------------------------------------------------------------
# SDV Metadata builder
# ---------------------------------------------------------------------------
def build_sdv_metadata(train_df: pd.DataFrame):
    """
    Build and return an SDV SingleTableMetadata object for the training data.

    Column type assignments:
    - geological_zone, rock_type, exploration_stage, supply_risk_flag → categorical
    - All remaining columns → numerical
    """
    from sdv.metadata import SingleTableMetadata

    metadata = SingleTableMetadata()
    metadata.detect_from_dataframe(train_df)

    # The training subset has no ID column (location_id is excluded), but SDV's
    # auto-detection marks an all-unique column (here: latitude) as primary key.
    # Remove that key only; no dataset column is removed or changed.
    if metadata.primary_key is not None:
        logger.info("Removing auto-detected primary key '%s' (training data has no ID column).",
                    metadata.primary_key)
        metadata.remove_primary_key()

    # Override categorical columns (SDV may misclassify some)
    for col in CATEGORICAL_COLS:
        if col in train_df.columns:
            metadata.update_column(column_name=col, sdtype="categorical")

    # Explicitly mark numerical columns
    numerical_cols = [
        c for c in train_df.columns if c not in CATEGORICAL_COLS
    ]
    for col in numerical_cols:
        metadata.update_column(column_name=col, sdtype="numerical")

    logger.info("SDV metadata built. %d columns configured.", len(train_df.columns))
    return metadata


# ---------------------------------------------------------------------------
# Synthesizer: GaussianCopula (primary)
# ---------------------------------------------------------------------------
def train_gaussian_copula(train_df: pd.DataFrame, metadata) -> object:
    """
    Train a GaussianCopulaSynthesizer on the training data.

    Why GaussianCopula is the primary choice for this dataset:
    - 500 training rows is at the lower bound for reliable GAN training.
    - Gaussian copulas model the correlation structure via rank transforms
      and a multivariate Gaussian, which is analytically tractable.
    - Training involves no gradient descent, so runtimes are short.
    - SDV quality benchmarks show GaussianCopula often outperforms CTGAN
      on datasets with < 1 000 rows.

    Reproducibility (SDV 1.11): RDT preprocessing seeds itself from a hash of
    each column, and SDV seeds the first sample() after fit() with its own
    constant (see sdv_sampling_seed()). RANDOM_SEED is therefore not what
    controls GaussianCopula output; it is recorded as the project seed only.
    """
    from sdv.single_table import GaussianCopulaSynthesizer

    logger.info("Training GaussianCopulaSynthesizer (SDV sampling seed=%s)…", sdv_sampling_seed())
    synthesizer = GaussianCopulaSynthesizer(
        metadata,
        enforce_min_max_values=True,
        enforce_rounding=True,
        numerical_distributions={"manganese_grade_pct": "gaussian_kde"},  # bimodal column: non-parametric KDE
    )
    synthesizer.fit(train_df)
    logger.info("GaussianCopula training complete.")
    return synthesizer


# ---------------------------------------------------------------------------
# Synthesizer: zone-conditional GaussianCopula (default strategy)
# ---------------------------------------------------------------------------
STRATEGIES = {
    "zone_conditional": "ZoneConditionalGaussianCopula (one GaussianCopulaSynthesizer per geological zone)",
    "zone_hierarchical": ("ZoneHierarchicalGaussianCopula (per-zone GaussianCopula on pooled "
                          "grade-cluster and rock-effect transforms)"),
    "single": "GaussianCopulaSynthesizer",
}
ZONE_STRATEGIES = ("zone_conditional", "zone_hierarchical")


def train_zone_hierarchical(train_df: pd.DataFrame):
    """
    Train the two-level zone_hierarchical model (see generative_ai/zone_conditional.py):
    pooled data-driven grade clusters and partially pooled rock-type effects, then
    one GaussianCopula per geological zone on the transformed columns.
    """
    from generative_ai.zone_conditional import ZoneHierarchicalSynthesizer

    logger.info("Training ZoneHierarchicalSynthesizer…")
    synthesizer = ZoneHierarchicalSynthesizer(metadata_builder=build_sdv_metadata,
                                              random_seed=RANDOM_SEED)
    synthesizer.fit(train_df)
    logger.info("Zone-hierarchical training complete: %s", synthesizer.describe())
    return synthesizer


def train_zone_conditional(train_df: pd.DataFrame):
    """
    Train one GaussianCopula per geological zone (see generative_ai/zone_conditional.py).
    Preserves zone proportions, zone-level Mn-grade distributions and zone coordinate
    ranges, and replaces min/max clamping with range-rejection sampling.
    """
    from generative_ai.zone_conditional import ZoneConditionalSynthesizer

    logger.info("Training ZoneConditionalSynthesizer (per-zone GaussianCopula)…")
    synthesizer = ZoneConditionalSynthesizer(metadata_builder=build_sdv_metadata,
                                             random_seed=RANDOM_SEED)
    synthesizer.fit(train_df)
    logger.info("Zone-conditional training complete: %s", synthesizer.zone_counts_)
    return synthesizer


# ---------------------------------------------------------------------------
# Synthesizer: CTGAN (secondary / academic comparison)
# ---------------------------------------------------------------------------
def train_ctgan(train_df: pd.DataFrame, metadata, epochs: int = 300) -> object:
    """
    Train a CTGANSynthesizer on the training data.

    CTGAN suitability note (500 rows):
    - CTGAN is a conditional GAN designed for tabular data.
    - Minimum recommended training size: ideally 1 000+ rows.
    - With 500 rows, CTGAN CAN produce plausible data, but:
        * May overfit to training patterns.
        * Minority categories (Vizag_Shelf, Pre-feasibility) may be
          underrepresented or absent in synthetic output.
        * Training is stochastic. NumPy and PyTorch global generators are
          seeded with RANDOM_SEED before fit() (best effort: bit-identical
          results on multi-threaded CPU are not guaranteed).
    - Included for academic comparison only.
    - Epochs reduced to 300 (default: 300) to manage runtime.
    """
    import torch
    from sdv.single_table import CTGANSynthesizer

    logger.info("Training CTGANSynthesizer — epochs=%d (this may take 2–5 minutes)…", epochs)
    synthesizer = CTGANSynthesizer(
        metadata,
        epochs=epochs,
        verbose=False,
    )
    # CTGAN's fit() uses the global NumPy / PyTorch generators when no random
    # state is set, so seed them for reproducible training.
    np.random.seed(RANDOM_SEED)
    torch.manual_seed(RANDOM_SEED)
    synthesizer.fit(train_df)
    logger.info("CTGAN training complete.")
    return synthesizer


# ---------------------------------------------------------------------------
# Post-generation correction
# ---------------------------------------------------------------------------
def postprocess_synthetic(syn_df: pd.DataFrame, n_records: int = 500) -> pd.DataFrame:
    """
    Apply post-generation corrections to synthetic data:
    1. Clip numerical columns to valid geological ranges.
    2. Replace invalid categorical values with mode from valid set.
    3. Re-derive supply_risk_flag from production vs demand columns.
    4. Add metadata columns (location_id, data_source, generated_at, simulation_seed).

    Returns the corrected DataFrame with all 19 columns matching Stage 1 schema.
    """
    df = syn_df.copy()

    # 1. Clip numerical columns
    for col, (lo, hi) in CLIP_RULES.items():
        if col in df.columns:
            before = df[col].isna().sum()
            df[col] = pd.to_numeric(df[col], errors="coerce")
            df[col] = df[col].clip(lower=lo, upper=hi)
            if before > 0:
                df[col] = df[col].fillna((lo + hi) / 2)

    # 2. Fix categorical columns — replace any out-of-set values with the most
    #    frequent valid value in the column (ties broken alphabetically), or the
    #    alphabetically first valid category if no valid value is present.
    #    Deterministic: does not depend on Python's per-process set ordering.
    for col, valid_set in VALID_CATEGORIES.items():
        if col in df.columns:
            df[col] = df[col].astype(str)
            invalid_mask = ~df[col].isin(valid_set)
            if invalid_mask.any():
                counts = df.loc[~invalid_mask, col].value_counts()
                if counts.empty:
                    fallback = sorted(valid_set)[0]
                else:
                    fallback = sorted(counts[counts == counts.max()].index)[0]
                logger.warning(
                    "Column '%s': %d values outside valid set — replaced with '%s'.",
                    col, invalid_mask.sum(), fallback
                )
                df.loc[invalid_mask, col] = fallback

    # 3. Re-derive supply_risk_flag from actual demand vs production
    if "expected_demand_kt_yr" in df.columns and "predicted_production_kt_yr" in df.columns:
        df["supply_risk_flag"] = (
            df["expected_demand_kt_yr"] > df["predicted_production_kt_yr"]
        ).astype(int)

    # 4. Add metadata columns
    df = df.head(n_records).reset_index(drop=True)
    df.insert(0, "location_id",
              [f"SYN-LOC-{str(i+1).zfill(4)}" for i in range(len(df))])
    df["data_source"]    = "SYNTHETIC"
    df["generated_at"]   = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    df["simulation_seed"] = RANDOM_SEED

    # 5. Round floats for readability
    float_cols = df.select_dtypes(include="float64").columns
    df[float_cols] = df[float_cols].round(4)

    logger.info("Post-processing complete. Output shape: %s", df.shape)
    return df


# ---------------------------------------------------------------------------
# Save outputs
# ---------------------------------------------------------------------------
def save_synthetic_dataset(
    df: pd.DataFrame,
    synthesizer_name: str,
    n_training_rows: int | None = None,
    model_path: pathlib.Path | None = None,
    extra_metadata: dict | None = None,
) -> None:
    """
    Save synthetic CSV and generation metadata JSON.

    n_training_rows : actual number of rows the synthesizer was trained on
                      (recorded as null when not supplied by the caller).
    model_path      : path of the saved synthesizer, if one was saved.
    extra_metadata  : optional additional fields (e.g. strategy, zone quotas).
    """
    df.to_csv(SYNTHETIC_CSV, index=False)
    logger.info("Synthetic dataset saved → %s", SYNTHETIC_CSV)

    try:
        import importlib.metadata as _md
        sdv_version = _md.version("sdv")
    except Exception:
        sdv_version = None

    meta = {
        "project":          "Multimodal AI-Based Manganese Exploration",
        "stage":            "Stage 2 — Synthetic Data Generation",
        "synthesizer":      synthesizer_name,
        "n_synthetic_rows": len(df),
        "n_training_rows":  n_training_rows,
        "random_seed":      RANDOM_SEED,
        "sdv_sampling_seed": sdv_sampling_seed(),
        "seed_note": (
            "random_seed is the project seed (used for CTGAN training and the "
            "simulation_seed column). GaussianCopula sampling is seeded by SDV "
            "itself with sdv_sampling_seed."
        ),
        "sdv_version":      sdv_version,
        "model_file":       _project_relative(model_path) if model_path else None,
        "generated_at":     datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "disclaimer": (
            "ALL RECORDS ARE SYNTHETICALLY GENERATED from a simulated seed "
            "dataset. They do NOT represent real geological field measurements "
            "and must not be used for real mineral exploration decisions."
        ),
        "columns": list(df.columns),
        "synthesizer_selection_rationale": (
            "GaussianCopulaSynthesizer was chosen as the primary synthesizer "
            "because 500 training records are at the lower bound for reliable "
            "CTGAN training. Gaussian copula provides better statistical "
            "fidelity and reproducibility for small tabular datasets."
        ),
    }
    if extra_metadata:
        meta.update(extra_metadata)
    with open(METADATA_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    logger.info("Synthetic metadata saved → %s", METADATA_PATH)


# ---------------------------------------------------------------------------
# Main generation function
# ---------------------------------------------------------------------------
def generate_synthetic_dataset(
    n_records: int = 500,
    use_ctgan: bool = False,
    ctgan_epochs: int = 300,
    save_model: bool = True,
    strategy: str = "zone_hierarchical",
) -> tuple[pd.DataFrame, pd.DataFrame, object]:
    """
    Full synthetic data generation pipeline.

    Parameters
    ----------
    n_records : int
        Number of synthetic records to generate. Default 500.
    use_ctgan : bool
        If True, use CTGANSynthesizer instead of GaussianCopula.
        Default False (GaussianCopula recommended for 500 rows).
    ctgan_epochs : int
        Number of training epochs for CTGAN. Only used when use_ctgan=True.
    save_model : bool
        If True (default), save the fitted synthesizer to MODEL_PATH right
        after fitting (before sampling), so a reloaded model's first sample()
        reproduces this run. Reload with load_saved_synthesizer().
    strategy : str
        GaussianCopula strategy when use_ctgan=False:
        "zone_hierarchical" (default) — per-zone GaussianCopula on pooled grade-cluster
            and rock-effect transforms (the only strategy meeting all acceptance criteria);
        "zone_conditional" — one GaussianCopula per geological zone (comparison);
        "single" — one GaussianCopula for the whole table (previous behaviour).

    Returns
    -------
    original_df  : pd.DataFrame — full simulated dataset (500 rows, 19 cols)
    synthetic_df : pd.DataFrame — synthetic dataset (500 rows, 19 cols)
    synthesizer  : trained SDV synthesizer object
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy '{strategy}'. Options: {sorted(STRATEGIES)}")
    logger.info("=" * 65)
    logger.info("STAGE 2 — Synthetic Data Generation")
    logger.info("DISCLAIMER: Output is SYNTHETIC DATA (trained on SIMULATED seed).")
    logger.info("=" * 65)

    # Step 1: Load and preprocess
    original_df, train_df = load_and_preprocess()

    # Step 2: Build metadata
    metadata = build_sdv_metadata(train_df)

    # Step 3: Train synthesizer
    if use_ctgan:
        synthesizer = train_ctgan(train_df, metadata, epochs=ctgan_epochs)
        synthesizer_name = f"CTGANSynthesizer (epochs={ctgan_epochs})"
    elif strategy == "zone_conditional":
        synthesizer = train_zone_conditional(train_df)
        synthesizer_name = STRATEGIES["zone_conditional"]
    elif strategy == "zone_hierarchical":
        synthesizer = train_zone_hierarchical(train_df)
        synthesizer_name = STRATEGIES["zone_hierarchical"]
    else:
        synthesizer = train_gaussian_copula(train_df, metadata)
        synthesizer_name = STRATEGIES["single"]

    logger.info("Synthesizer: %s", synthesizer_name)

    # Step 3b: Save the fitted model before sampling (sampling advances its RNG)
    model_path = None
    if save_model:
        synthesizer.save(str(MODEL_PATH))
        model_path = MODEL_PATH
        logger.info("Fitted synthesizer saved → %s", MODEL_PATH)

    # Step 4: Generate
    zone_mode = (not use_ctgan) and strategy in ZONE_STRATEGIES
    logger.info("Sampling %d synthetic records…", n_records)
    # Single-table strategies request 10 % extra rows (previous behaviour). The
    # zone-conditional strategy samples exactly n_records so that zone quotas
    # are exact; it already rejects out-of-range rows internally.
    raw_synthetic = synthesizer.sample(num_rows=n_records if zone_mode else int(n_records * 1.1))
    logger.info("Raw synthetic shape: %s", raw_synthetic.shape)

    # Step 5: Post-process
    synthetic_df = postprocess_synthetic(raw_synthetic, n_records=n_records)

    # Step 6: Save
    extra = {"strategy": "ctgan" if use_ctgan else strategy}
    if zone_mode:
        from generative_ai.zone_conditional import allocate_quotas
        extra.update({
            "zone_training_counts": synthesizer.zone_counts_,
            "zone_quotas": allocate_quotas(synthesizer.zone_counts_, n_records),
            "zone_sampling_stats": synthesizer.last_sampling_stats_,
            "range_handling": "rejection sampling within each zone's observed [min, max]; no clamping",
        })
        if strategy == "zone_hierarchical":
            extra["hierarchical_level1"] = synthesizer.describe()
    save_synthetic_dataset(synthetic_df, synthesizer_name,
                           n_training_rows=len(train_df), model_path=model_path,
                           extra_metadata=extra)

    logger.info("Stage 2 generation complete. %d synthetic records ready.", len(synthetic_df))
    return original_df, synthetic_df, synthesizer


def load_saved_synthesizer(path: pathlib.Path = MODEL_PATH):
    """
    Load a synthesizer saved by generate_synthetic_dataset().

    SECURITY: SDV stores models with cloudpickle. Loading a pickle file can
    execute arbitrary code, so only load files produced by this project.
    Requires the same SDV version (1.11.0) used to save the model.
    """
    path = pathlib.Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"No saved synthesizer at {path}. Run generative_ai/data_generator.py first."
        )
    import cloudpickle
    from generative_ai.zone_conditional import ZoneConditionalSynthesizer

    with open(path, "rb") as f:
        obj = cloudpickle.load(f)
    if isinstance(obj, ZoneConditionalSynthesizer):
        return obj
    from sdv.single_table import GaussianCopulaSynthesizer
    # Single-table SDV model: reload through BaseSynthesizer.load, which restores
    # whichever synthesizer class was saved and warns on SDV version mismatch.
    return GaussianCopulaSynthesizer.load(str(path))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # Default: GaussianCopula (fast, reliable for 500 rows)
    # Set use_ctgan=True in data_generator.py to train CTGAN instead
    generate_synthetic_dataset(n_records=500, use_ctgan=False)
