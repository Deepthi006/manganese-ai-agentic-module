"""
generative_ai/data_generator.py
=================================
Stage 2 — Orchestrator Script

Runs the full Stage 2 pipeline end-to-end:
  1. Loads and preprocesses the simulated dataset
  2. Trains the GaussianCopulaSynthesizer (default)
  3. Optionally compares with CTGAN
  4. Generates 500 synthetic records
  5. Runs quality evaluation
  6. Saves all outputs

USAGE
------
Default (GaussianCopula only, fast):
    python generative_ai/data_generator.py

With CTGAN comparison (adds ~3–5 minutes):
    python generative_ai/data_generator.py --ctgan

With custom record count:
    python generative_ai/data_generator.py --n-records 300

DISCLAIMER
-----------
All output is SYNTHETIC DATA generated from a SIMULATED seed dataset.
No output should be treated as real geological field data.
"""

import argparse
import json
import logging
import pathlib
import sys
from datetime import datetime

import pandas as pd

# Allow imports from project root when run as script
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from generative_ai.synthetic_generator import (
    _project_relative,
    generate_synthetic_dataset,
    build_sdv_metadata,
    load_and_preprocess,
    SYNTHETIC_CSV,
    SYNTHETIC_DIR,
    RANDOM_SEED,
    STRATEGIES,
)
from generative_ai.quality_evaluation import run_full_evaluation

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

OUTPUTS_DIR = pathlib.Path(__file__).resolve().parent.parent / "outputs" / "stage2_plots"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

REPORT_PATH = OUTPUTS_DIR / "stage2_quality_report.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stage 2 — Synthetic Geological Data Generation"
    )
    parser.add_argument(
        "--n-records", type=int, default=500,
        help="Number of synthetic records to generate (default: 500)"
    )
    parser.add_argument(
        "--ctgan", action="store_true",
        help="Also train CTGAN and compare quality (slower, ~3–5 min extra)"
    )
    parser.add_argument(
        "--ctgan-epochs", type=int, default=300,
        help="CTGAN training epochs (default: 300)"
    )
    parser.add_argument(
        "--strategy", choices=sorted(STRATEGIES), default="zone_hierarchical",
        help="GaussianCopula strategy: zone_hierarchical (default; per-zone models on pooled "
             "grade-cluster and rock-effect transforms), zone_conditional (one model per zone) "
             "or single (one model for the whole table)"
    )
    return parser.parse_args()


def run_ctgan_comparison(n_records: int, epochs: int) -> dict:
    """
    Train CTGAN synthesizer and generate a comparison synthetic dataset.
    Saves to data/synthetic/manganese_synthetic_ctgan.csv.

    Returns a dict with CTGAN quality stats for comparison.
    """
    logger.info("=" * 65)
    logger.info("CTGAN COMPARISON RUN")
    logger.info("Note: 500 training rows is below the recommended minimum")
    logger.info("for CTGAN (~1000+). Results may show mode collapse on")
    logger.info("minority categories (Vizag Shelf 9%%, Pre-feasibility 9%%).")
    logger.info("=" * 65)

    from generative_ai.synthetic_generator import (
        load_and_preprocess, build_sdv_metadata,
        train_ctgan, postprocess_synthetic,
        CLIP_RULES,
    )

    orig_df, train_df = load_and_preprocess()
    metadata = build_sdv_metadata(train_df)

    try:
        ctgan_synthesizer = train_ctgan(train_df, metadata, epochs=epochs)
        raw_ctgan = ctgan_synthesizer.sample(num_rows=int(n_records * 1.1))
        ctgan_df  = postprocess_synthetic(raw_ctgan, n_records=n_records)

        # Mark CTGAN records distinctly
        ctgan_df["data_source"] = "SYNTHETIC_CTGAN"
        ctgan_df["location_id"] = [f"CTGAN-LOC-{str(i+1).zfill(4)}" for i in range(len(ctgan_df))]

        ctgan_path = SYNTHETIC_DIR / "manganese_synthetic_ctgan.csv"
        ctgan_df.to_csv(ctgan_path, index=False)
        logger.info("CTGAN synthetic dataset saved → %s", ctgan_path)

        # Quick stats comparison
        from generative_ai.quality_evaluation import compare_statistics
        ctgan_stats = compare_statistics(orig_df, ctgan_df)

        return {
            "ctgan_records": len(ctgan_df),
            "ctgan_path": _project_relative(ctgan_path),
            "ctgan_stats": ctgan_stats.to_dict(),
            "ctgan_success": True,
        }

    except Exception as exc:
        logger.error("CTGAN training failed: %s", exc)
        return {"ctgan_success": False, "error": str(exc)}


def print_file_summary() -> None:
    """Print a table of all generated files."""
    base = pathlib.Path(__file__).resolve().parent.parent
    files = {
        "Synthetic CSV":               base / "data" / "synthetic" / "manganese_synthetic_dataset.csv",
        "Synthetic Metadata JSON":     base / "data" / "synthetic" / "synthetic_metadata.json",
        "CTGAN CSV (if trained)":      base / "data" / "synthetic" / "manganese_synthetic_ctgan.csv",
        "Distribution Plot":           OUTPUTS_DIR / "distribution_comparison.png",
        "Correlation Heatmaps":        OUTPUTS_DIR / "correlation_heatmaps.png",
        "Categorical Comparison":      OUTPUTS_DIR / "categorical_comparison.png",
        "Quality Summary Plot":        OUTPUTS_DIR / "quality_summary.png",
        "Statistics Comparison CSV":   OUTPUTS_DIR / "statistics_comparison.csv",
        "Orig Correlation Matrix CSV": OUTPUTS_DIR / "original_correlation_matrix.csv",
        "Syn Correlation Matrix CSV":  OUTPUTS_DIR / "synthetic_correlation_matrix.csv",
        "Quality Report JSON":         REPORT_PATH,
    }
    sep = "=" * 72
    print(f"\n{sep}")
    print("  STAGE 2 — GENERATED FILES")
    print(sep)
    for label, path in files.items():
        exists = path.exists()
        size   = f"{path.stat().st_size:,} B" if exists else "not generated"
        mark   = "[OK]" if exists else "[--]"
        print(f"  {mark}  {label:<35}  {size}")
    print(sep)


def main() -> None:
    args = parse_args()

    start_time = datetime.utcnow()
    logger.info("=" * 65)
    logger.info("STAGE 2 — Synthetic Data Generation Pipeline")
    logger.info("DISCLAIMER: Output is SYNTHETIC from SIMULATED seed data.")
    logger.info("=" * 65)

    # ── Step 1: Generate synthetic data (GaussianCopula) ─────────────────
    original_df, synthetic_df, synthesizer = generate_synthetic_dataset(
        n_records=args.n_records,
        use_ctgan=False,
        strategy=args.strategy,
    )
    synthesizer_name = STRATEGIES[args.strategy]

    # ── Step 2: Rebuild metadata for quality evaluation ───────────────────
    _, train_df = load_and_preprocess()
    metadata = build_sdv_metadata(train_df)

    # ── Step 3: Quality evaluation ────────────────────────────────────────
    eval_results = run_full_evaluation(
        orig=original_df,
        syn=synthetic_df,
        metadata=metadata,
        synthesizer_name=synthesizer_name,
    )

    # ── Step 4: Optionally run CTGAN comparison ───────────────────────────
    ctgan_results = {}
    if args.ctgan:
        ctgan_results = run_ctgan_comparison(args.n_records, args.ctgan_epochs)

    # ── Step 5: Save JSON report ──────────────────────────────────────────
    sdv_report = eval_results.get("sdv_report", {})
    report_data = {
        "stage":          "Stage 2 — Synthetic Data Generation",
        "run_timestamp":  start_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "synthesizer":    synthesizer_name,
        "strategy":       args.strategy,
        "n_original":     len(original_df),
        "n_synthetic":    len(synthetic_df),
        "random_seed":    RANDOM_SEED,
        "sdv_overall_score": (
            round(sdv_report.get("overall_score", 0) * 100, 2)
            if sdv_report.get("sdv_available") else "unavailable"
        ),
        "statistics_comparison": eval_results["statistics"].to_dict(orient="records"),
        "zone_statistics": eval_results.get("zone_statistics", {}),
        "rock_statistics": eval_results.get("rock_statistics", {}),
        "ctgan_comparison": ctgan_results,
        "output_files": {
            "synthetic_csv":         _project_relative(SYNTHETIC_CSV),
            "distribution_plot":     (_project_relative(eval_results["distribution_plot"]) if eval_results.get("distribution_plot") else ""),
            "heatmap_plot":          (_project_relative(eval_results["heatmap_plot"]) if eval_results.get("heatmap_plot") else ""),
            "categorical_plot":      (_project_relative(eval_results["categorical_plot"]) if eval_results.get("categorical_plot") else ""),
            "quality_summary_plot":  (_project_relative(eval_results["quality_summary_plot"]) if eval_results.get("quality_summary_plot") else ""),
            "comparison_table_csv":  (_project_relative(eval_results["comparison_table"]) if eval_results.get("comparison_table") else ""),
        },
        "disclaimer": (
            "ALL SYNTHETIC RECORDS are generated from a SIMULATED seed dataset. "
            "They do NOT represent real geological field observations. "
            "High statistical similarity to the seed does not imply geological validity. "
            "Real field validation is required before operational use."
        ),
    }

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
    logger.info("Quality report JSON saved → %s", REPORT_PATH)

    elapsed = (datetime.utcnow() - start_time).seconds
    logger.info("Stage 2 complete in %ds.", elapsed)

    print_file_summary()


if __name__ == "__main__":
    main()
