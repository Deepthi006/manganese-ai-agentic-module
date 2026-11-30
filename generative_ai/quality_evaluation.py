"""
generative_ai/quality_evaluation.py
======================================
Stage 2 — Synthetic Data Quality Evaluation

Compares the original simulated dataset against the SDV-generated
synthetic dataset using:
  1. Descriptive statistics (mean, std, min, max per column)
  2. SDV evaluate_quality() — Column Shapes + Column Pair Trends
  3. SDV run_diagnostic() — data validity checks
  4. Pearson correlation matrix comparison
  5. Distribution comparison plots (KDE + histogram overlay)
  6. Correlation heatmaps (side-by-side)
  7. Quality summary table

IMPORTANT LIMITATION NOTE
--------------------------
All quality metrics here measure how well the synthetic data
reproduces patterns in the SIMULATED seed dataset — not how well
it matches real geological ground-truth. A high SDV quality score
(e.g. 90 %) means the synthetic data mirrors the simulated data,
NOT that either dataset is geologically accurate. Both datasets
require validation against real field observations before any
mineralogical interpretation.

Usage:
    python generative_ai/quality_evaluation.py
    OR imported as a module from data_generator.py
"""

import logging
import pathlib
import warnings
from typing import Optional

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")          # Non-interactive backend (saves files, no display needed)
import matplotlib.pyplot as plt
import seaborn as sns

logger = logging.getLogger(__name__)
warnings.filterwarnings("ignore", category=FutureWarning)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR       = pathlib.Path(__file__).resolve().parent.parent
SIMULATED_CSV  = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"
SYNTHETIC_CSV  = BASE_DIR / "data" / "synthetic" / "manganese_synthetic_dataset.csv"
OUTPUTS_DIR    = BASE_DIR / "outputs" / "stage2_plots"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

NUMERIC_FEATURES = [
    "latitude", "longitude", "depth_to_ore_m",
    "iron_content_pct", "manganese_grade_pct", "magnetic_intensity_nT",
    "prospectivity_score", "estimated_tonnage_Mt", "resource_uncertainty_pct",
    "predicted_production_kt_yr", "expected_demand_kt_yr",
]
CATEGORICAL_FEATURES = ["geological_zone", "rock_type", "exploration_stage"]

# Seaborn theme
sns.set_theme(style="darkgrid", palette="muted", font_scale=0.9)
ORIG_COLOR = "#2196F3"   # Blue  — original/simulated
SYN_COLOR  = "#FF5722"   # Orange — synthetic


# ---------------------------------------------------------------------------
# 1. Descriptive statistics comparison
# ---------------------------------------------------------------------------
def compare_statistics(
    orig: pd.DataFrame,
    syn: pd.DataFrame,
    features: Optional[list] = None,
) -> pd.DataFrame:
    """
    Compute mean, std, min, max for each numeric feature in original
    and synthetic datasets. Return a comparison DataFrame.
    """
    if features is None:
        features = [f for f in NUMERIC_FEATURES if f in orig.columns and f in syn.columns]

    rows = []
    for col in features:
        o = orig[col].dropna()
        s = syn[col].dropna()
        rows.append({
            "feature":       col,
            "orig_mean":     round(o.mean(), 4),
            "syn_mean":      round(s.mean(), 4),
            "mean_diff_pct": round(abs(o.mean() - s.mean()) / (abs(o.mean()) + 1e-9) * 100, 2),
            "orig_std":      round(o.std(), 4),
            "syn_std":       round(s.std(), 4),
            "orig_min":      round(o.min(), 4),
            "syn_min":       round(s.min(), 4),
            "orig_max":      round(o.max(), 4),
            "syn_max":       round(s.max(), 4),
        })

    df_stats = pd.DataFrame(rows)
    logger.info("Descriptive statistics comparison computed for %d features.", len(features))
    return df_stats


# ---------------------------------------------------------------------------
# 2. SDV Quality Report
# ---------------------------------------------------------------------------
def run_sdv_quality_report(
    orig: pd.DataFrame,
    syn: pd.DataFrame,
    metadata,
) -> dict:
    """
    Run SDV's evaluate_quality() and run_diagnostic() on the datasets.

    Returns a dict with:
      - overall_score : float (0–1)
      - column_shapes : DataFrame (per-column fidelity scores)
      - pair_trends   : float (average column-pair trend score)
      - diagnostic    : diagnostic report object
    """
    try:
        from sdv.evaluation.single_table import evaluate_quality, run_diagnostic

        # Columns that exist in both (drop metadata columns not in training)
        exclude = ["location_id", "data_source", "generated_at", "simulation_seed"]
        orig_eval = orig.drop(columns=exclude, errors="ignore").copy()
        syn_eval  = syn.drop(columns=exclude, errors="ignore").copy()

        # Align column dtypes
        if "supply_risk_flag" in orig_eval.columns:
            orig_eval["supply_risk_flag"] = orig_eval["supply_risk_flag"].astype(str)
        if "supply_risk_flag" in syn_eval.columns:
            syn_eval["supply_risk_flag"] = syn_eval["supply_risk_flag"].astype(str)

        logger.info("Running SDV quality evaluation…")
        quality_report = evaluate_quality(
            real_data=orig_eval,
            synthetic_data=syn_eval,
            metadata=metadata,
            verbose=False,
        )

        overall_score = quality_report.get_score()
        properties    = quality_report.get_properties()
        col_shapes    = quality_report.get_details(property_name="Column Shapes")

        logger.info("SDV Overall Quality Score: %.4f (%.1f%%)", overall_score, overall_score * 100)

        logger.info("Running SDV diagnostic…")
        diag_report = run_diagnostic(
            real_data=orig_eval,
            synthetic_data=syn_eval,
            metadata=metadata,
            verbose=False,
        )

        return {
            "overall_score": overall_score,
            "properties":    properties,
            "column_shapes": col_shapes,
            "diagnostic":    diag_report,
            "sdv_available": True,
        }

    except Exception as exc:
        logger.warning("SDV quality report failed: %s — falling back to manual metrics.", exc)
        return {"sdv_available": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 2b. Zone-level comparison
# ---------------------------------------------------------------------------
GRADE_COL = "manganese_grade_pct"
ZONE_COL = "geological_zone"
# The simulated grade has two clusters (≈13.2–18.4 % and ≈26.8–31.9 %); 24 % separates them.
GRADE_CLUSTER_SPLIT = 24.0
BOUNDARY_TOLERANCE_PP = 0.2


def compare_zone_statistics(orig: pd.DataFrame, syn: pd.DataFrame) -> dict:
    """
    Compare original and synthetic data zone by zone (JSON-serialisable result):
    counts, mean Mn grade (with the original zone's standard error), high-cluster
    share, zone ranking (Spearman), share of coordinates / numeric values inside
    each original zone's observed range, and boundary mass (rows within 0.2 pp of
    the original zone's min or max grade).
    """
    if ZONE_COL not in orig.columns or ZONE_COL not in syn.columns:
        return {"available": False}
    numeric = [c for c in NUMERIC_FEATURES if c in orig.columns and c in syn.columns]
    zones = sorted(orig[ZONE_COL].unique())
    per_zone, outside_rows, coord_inside = {}, 0, 0
    lo_g = orig.groupby(ZONE_COL)[GRADE_COL].min()
    hi_g = orig.groupby(ZONE_COL)[GRADE_COL].max()
    for z in zones:
        o, s = orig[orig[ZONE_COL] == z], syn[syn[ZONE_COL] == z]
        se = float(o[GRADE_COL].std() / np.sqrt(len(o)))
        in_range = pd.Series(True, index=s.index)
        for c in numeric:
            in_range &= s[c].between(o[c].min(), o[c].max())
        coords = s["latitude"].between(o["latitude"].min(), o["latitude"].max()) & \
                 s["longitude"].between(o["longitude"].min(), o["longitude"].max())
        outside_rows += int((~in_range).sum())
        coord_inside += int(coords.sum())
        syn_mean = float(s[GRADE_COL].mean()) if len(s) else float("nan")
        per_zone[z] = {
            "orig_n": int(len(o)), "syn_n": int(len(s)),
            "orig_mean_grade": round(float(o[GRADE_COL].mean()), 3),
            "syn_mean_grade": round(syn_mean, 3),
            "mean_diff_pp": round(syn_mean - float(o[GRADE_COL].mean()), 3),
            "orig_se": round(se, 3),
            "within_3se": bool(abs(syn_mean - o[GRADE_COL].mean()) <= 3 * se),
            "orig_high_share": round(float((o[GRADE_COL] > GRADE_CLUSTER_SPLIT).mean()), 3),
            "syn_high_share": round(float((s[GRADE_COL] > GRADE_CLUSTER_SPLIT).mean()), 3) if len(s) else None,
        }
        if len(s):
            per_zone[z]["high_share_diff"] = round(per_zone[z]["syn_high_share"] - per_zone[z]["orig_high_share"], 3)
    om = pd.Series({z: per_zone[z]["orig_mean_grade"] for z in zones})
    sm = pd.Series({z: per_zone[z]["syn_mean_grade"] for z in zones})
    o_rank, s_rank = om.sort_values(ascending=False).index.tolist(), sm.sort_values(ascending=False).index.tolist()
    near = ((syn[GRADE_COL] - syn[ZONE_COL].map(lo_g)).abs() <= BOUNDARY_TOLERANCE_PP) | \
           ((syn[ZONE_COL].map(hi_g) - syn[GRADE_COL]).abs() <= BOUNDARY_TOLERANCE_PP)
    result = {
        "available": True,
        "zones": per_zone,
        "orig_ranking": o_rank,
        "syn_ranking": s_rank,
        "spearman_zone_mean_rank": round(float(om.rank().corr(sm.rank())), 4),
        "top_zone_match": o_rank[0] == s_rank[0],
        "bottom_two_match": set(o_rank[-2:]) == set(s_rank[-2:]),
        "mean_abs_zone_mean_error_pp": round(float((sm - om).abs().mean()), 3),
        "coords_inside_orig_zone_range_pct": round(coord_inside / max(len(syn), 1) * 100, 2),
        "rows_outside_orig_zone_ranges": outside_rows,
        "boundary_mass_pct": round(float(near.mean() * 100), 2),
    }
    logger.info("Zone comparison: Spearman %.3f | boundary mass %.2f%% | coords inside %.1f%%",
                result["spearman_zone_mean_rank"], result["boundary_mass_pct"],
                result["coords_inside_orig_zone_range_pct"])
    return result


ROCK_COL = "rock_type"
MAGNETIC_COL = "magnetic_intensity_nT"
PROSPECTIVITY_COL = "prospectivity_score"
IRON_COL = "iron_content_pct"


def compare_rock_statistics(orig: pd.DataFrame, syn: pd.DataFrame) -> dict:
    """
    Rock-type and grade-structure comparison (JSON-serialisable):
      - per rock type: counts, mean magnetic intensity and mean prospectivity, each
        with the original group's standard error and a within-3-SE flag
      - correlation of the data-driven high-magnetic rock group with magnetic intensity
      - grade share inside the original's empty gap (largest-gap detection)
      - grade KS statistic, corr(grade, prospectivity), within-cluster corr(grade, iron)
    """
    from scipy.stats import ks_2samp
    from generative_ai.zone_conditional import detect_grade_clusters

    if ROCK_COL not in orig.columns or ROCK_COL not in syn.columns:
        return {"available": False}
    per_rock = {}
    for rock, o in orig.groupby(ROCK_COL):
        s = syn[syn[ROCK_COL] == rock]
        entry = {"orig_n": int(len(o)), "syn_n": int(len(s))}
        for col, key in ((MAGNETIC_COL, "magnetic"), (PROSPECTIVITY_COL, "prospectivity")):
            se = float(o[col].std() / np.sqrt(len(o)))
            sm = float(s[col].mean()) if len(s) else float("nan")
            entry.update({
                f"orig_{key}_mean": round(float(o[col].mean()), 3), f"syn_{key}_mean": round(sm, 3),
                f"{key}_se": round(se, 3), f"{key}_within_3se": bool(abs(sm - o[col].mean()) <= 3 * se),
            })
        per_rock[str(rock)] = entry
    rock_mag = orig.groupby(ROCK_COL)[MAGNETIC_COL].mean()
    high_mag_rocks = sorted(rock_mag[rock_mag > orig[MAGNETIC_COL].mean()].index.tolist())

    def _group_corr(df):
        g = df[ROCK_COL].isin(high_mag_rocks).astype(float)
        return round(float(np.corrcoef(g, df[MAGNETIC_COL])[0, 1]), 4) if g.std() > 0 else None

    clusters = detect_grade_clusters(orig[GRADE_COL])
    result = {
        "available": True,
        "rocks": per_rock,
        "high_magnetic_rocks": high_mag_rocks,
        "orig_corr_highmag_group_magnetic": _group_corr(orig),
        "syn_corr_highmag_group_magnetic": _group_corr(syn),
        "grade_ks_stat": round(float(ks_2samp(orig[GRADE_COL], syn[GRADE_COL]).statistic), 4),
        "orig_corr_grade_prospectivity": round(float(orig[GRADE_COL].corr(orig[PROSPECTIVITY_COL])), 4),
        "syn_corr_grade_prospectivity": round(float(syn[GRADE_COL].corr(syn[PROSPECTIVITY_COL])), 4),
    }
    if clusters:
        in_gap = syn[GRADE_COL].gt(clusters["low_max"]) & syn[GRADE_COL].lt(clusters["high_min"])
        result["grade_gap"] = [round(clusters["low_max"], 3), round(clusters["high_min"], 3)]
        result["syn_grade_gap_share_pct"] = round(float(in_gap.mean() * 100), 2)
        for name, d in (("orig", orig), ("syn", syn)):
            low = d[GRADE_COL] <= clusters["split"]
            result[f"{name}_within_cluster_corr_grade_iron"] = {
                k: round(float(d.loc[m, GRADE_COL].corr(d.loc[m, IRON_COL])), 4)
                for k, m in (("low", low), ("high", ~low)) if m.sum() > 2
            }
    # Informational only (no pass/fail threshold)
    info = {"magnetic_sd_by_rock": {
        str(r): {"orig": round(float(o[MAGNETIC_COL].std()), 2),
                 "syn": round(float(syn.loc[syn[ROCK_COL] == r, MAGNETIC_COL].std()), 2)}
        for r, o in orig.groupby(ROCK_COL)}}
    if clusters:
        info["prospectivity_high_minus_low"] = {
            name: round(float(d.loc[d[GRADE_COL] > clusters["split"], PROSPECTIVITY_COL].mean()
                              - d.loc[d[GRADE_COL] <= clusters["split"], PROSPECTIVITY_COL].mean()), 3)
            for name, d in (("orig", orig), ("syn", syn))}
    result["informational"] = info
    logger.info("Rock comparison: high-mag group corr orig %s / syn %s | grade KS %.3f",
                result["orig_corr_highmag_group_magnetic"], result["syn_corr_highmag_group_magnetic"],
                result["grade_ks_stat"])
    return result


# ---------------------------------------------------------------------------
# 3. Correlation matrices
# ---------------------------------------------------------------------------
def compute_correlation_matrices(
    orig: pd.DataFrame,
    syn: pd.DataFrame,
    features: Optional[list] = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Compute Pearson correlation matrices for numeric features.
    Returns (orig_corr, syn_corr).
    """
    if features is None:
        features = [f for f in NUMERIC_FEATURES if f in orig.columns and f in syn.columns]

    orig_corr = orig[features].corr(method="pearson").round(4)
    syn_corr  = syn[features].corr(method="pearson").round(4)
    return orig_corr, syn_corr


# ---------------------------------------------------------------------------
# 4. Distribution plots
# ---------------------------------------------------------------------------
def plot_distributions(
    orig: pd.DataFrame,
    syn: pd.DataFrame,
    features: Optional[list] = None,
    save: bool = True,
) -> pathlib.Path:
    """
    Generate KDE + histogram overlay plots comparing original and
    synthetic distributions for each numeric feature.
    Saved to outputs/stage2_plots/distribution_comparison.png
    """
    if features is None:
        features = [f for f in NUMERIC_FEATURES if f in orig.columns and f in syn.columns]

    n_cols = 3
    n_rows = int(np.ceil(len(features) / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(18, n_rows * 4))
    axes = axes.flatten()

    fig.suptitle(
        "Distribution Comparison: Original (Simulated) vs Synthetic Data\n"
        "⚠  Both datasets are artificially generated — not real geological observations",
        fontsize=13, fontweight="bold", y=1.01, color="#333333"
    )

    for i, col in enumerate(features):
        ax = axes[i]
        o_data = orig[col].dropna()
        s_data = syn[col].dropna()

        ax.hist(o_data, bins=30, alpha=0.4, color=ORIG_COLOR, label="Original (Simulated)",
                density=True, edgecolor="white", linewidth=0.3)
        ax.hist(s_data, bins=30, alpha=0.4, color=SYN_COLOR,  label="Synthetic",
                density=True, edgecolor="white", linewidth=0.3)

        try:
            o_data.plot.kde(ax=ax, color=ORIG_COLOR, linewidth=2.0, label="_nolegend_")
            s_data.plot.kde(ax=ax, color=SYN_COLOR,  linewidth=2.0, linestyle="--", label="_nolegend_")
        except Exception:
            pass

        ax.set_title(col.replace("_", " ").title(), fontsize=10, fontweight="bold")
        ax.set_xlabel("")
        ax.set_ylabel("Density", fontsize=8)
        ax.legend(fontsize=7)

    # Hide empty subplots
    for j in range(len(features), len(axes)):
        axes[j].set_visible(False)

    plt.tight_layout()

    out_path = OUTPUTS_DIR / "distribution_comparison.png"
    if save:
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        logger.info("Distribution plot saved → %s", out_path)
    plt.close(fig)
    return out_path


# ---------------------------------------------------------------------------
# 5. Correlation heatmaps
# ---------------------------------------------------------------------------
def plot_correlation_heatmaps(
    orig_corr: pd.DataFrame,
    syn_corr: pd.DataFrame,
    save: bool = True,
) -> pathlib.Path:
    """
    Plot side-by-side Pearson correlation heatmaps for original and synthetic data.
    Saved to outputs/stage2_plots/correlation_heatmaps.png
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(22, 9))

    kws = dict(annot=True, fmt=".2f", linewidths=0.4, linecolor="#444",
               annot_kws={"size": 7}, cmap="RdYlGn", vmin=-1, vmax=1,
               square=True, cbar_kws={"shrink": 0.7})

    sns.heatmap(orig_corr, ax=ax1, **kws)
    ax1.set_title("Original (Simulated) — Pearson Correlation",
                  fontsize=12, fontweight="bold", pad=12)
    ax1.tick_params(axis="x", rotation=45, labelsize=7)
    ax1.tick_params(axis="y", rotation=0,  labelsize=7)

    sns.heatmap(syn_corr, ax=ax2, **kws)
    ax2.set_title("Synthetic — Pearson Correlation",
                  fontsize=12, fontweight="bold", pad=12)
    ax2.tick_params(axis="x", rotation=45, labelsize=7)
    ax2.tick_params(axis="y", rotation=0,  labelsize=7)

    fig.suptitle(
        "Correlation Structure Comparison\n"
        "⚠  Synthetic data mirrors simulated seed — not real geological ground truth",
        fontsize=13, fontweight="bold", y=1.01
    )
    plt.tight_layout()

    out_path = OUTPUTS_DIR / "correlation_heatmaps.png"
    if save:
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        logger.info("Correlation heatmap saved → %s", out_path)
    plt.close(fig)
    return out_path


# ---------------------------------------------------------------------------
# 6. Categorical distribution comparison bar charts
# ---------------------------------------------------------------------------
def plot_categorical_distributions(
    orig: pd.DataFrame,
    syn: pd.DataFrame,
    features: Optional[list] = None,
    save: bool = True,
) -> pathlib.Path:
    """
    Bar chart comparison of categorical column distributions.
    Saved to outputs/stage2_plots/categorical_comparison.png
    """
    if features is None:
        features = [f for f in CATEGORICAL_FEATURES if f in orig.columns and f in syn.columns]

    fig, axes = plt.subplots(1, len(features), figsize=(22, 6))
    if len(features) == 1:
        axes = [axes]

    fig.suptitle(
        "Categorical Distribution Comparison: Original vs Synthetic\n"
        "⚠  Both datasets are artificially generated",
        fontsize=13, fontweight="bold"
    )

    for ax, col in zip(axes, features):
        o_counts = orig[col].value_counts(normalize=True).sort_index()
        s_counts = syn[col].value_counts(normalize=True).sort_index()
        all_cats = sorted(set(o_counts.index) | set(s_counts.index))

        x = np.arange(len(all_cats))
        width = 0.38

        orig_vals = [o_counts.get(c, 0) for c in all_cats]
        syn_vals  = [s_counts.get(c, 0) for c in all_cats]

        bars1 = ax.bar(x - width/2, orig_vals, width, color=ORIG_COLOR, alpha=0.8,
                       label="Original (Simulated)", edgecolor="white")
        bars2 = ax.bar(x + width/2, syn_vals,  width, color=SYN_COLOR,  alpha=0.8,
                       label="Synthetic", edgecolor="white")

        ax.set_xticks(x)
        ax.set_xticklabels(
            [c.replace("_", "\n").replace(" (", "\n(") for c in all_cats],
            fontsize=7, rotation=0, ha="center"
        )
        ax.set_title(col.replace("_", " ").title(), fontsize=11, fontweight="bold")
        ax.set_ylabel("Proportion", fontsize=9)
        ax.set_ylim(0, max(max(orig_vals), max(syn_vals)) * 1.3)
        ax.legend(fontsize=8)

    plt.tight_layout()

    out_path = OUTPUTS_DIR / "categorical_comparison.png"
    if save:
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        logger.info("Categorical comparison plot saved → %s", out_path)
    plt.close(fig)
    return out_path


# ---------------------------------------------------------------------------
# 7. Quality summary dashboard
# ---------------------------------------------------------------------------
def plot_quality_summary(
    stats_df: pd.DataFrame,
    sdv_results: dict,
    save: bool = True,
    n_original: Optional[int] = None,
    n_synthetic: Optional[int] = None,
    synthesizer_name: str = "GaussianCopula",
) -> pathlib.Path:
    """
    Generate a quality summary figure showing:
    - Per-feature mean difference % (bar chart)
    - SDV quality score gauge (if available)
    - Text summary panel with disclaimers
    Saved to outputs/stage2_plots/quality_summary.png
    """
    fig = plt.figure(figsize=(18, 8))
    gs  = fig.add_gridspec(1, 3, wspace=0.4)

    # ── Panel 1: Mean difference % per feature ──────────────────────────────
    ax1 = fig.add_subplot(gs[0, :2])
    colors = ["#4CAF50" if v < 5 else "#FF9800" if v < 15 else "#F44336"
              for v in stats_df["mean_diff_pct"]]
    bars = ax1.barh(stats_df["feature"], stats_df["mean_diff_pct"],
                    color=colors, edgecolor="white", linewidth=0.5)
    ax1.axvline(5,  color="#4CAF50", linestyle="--", linewidth=1.2, alpha=0.7, label="5% threshold")
    ax1.axvline(15, color="#F44336", linestyle="--", linewidth=1.2, alpha=0.7, label="15% threshold")
    ax1.set_xlabel("Mean Absolute Difference (%)", fontsize=10)
    ax1.set_title("Feature-wise Mean Difference: Original vs Synthetic",
                  fontsize=11, fontweight="bold")
    ax1.legend(fontsize=8)
    for bar, val in zip(bars, stats_df["mean_diff_pct"]):
        ax1.text(bar.get_width() + 0.2, bar.get_y() + bar.get_height()/2,
                 f"{val:.1f}%", va="center", fontsize=7)

    # ── Panel 2: Text summary ────────────────────────────────────────────────
    ax2 = fig.add_subplot(gs[0, 2])
    ax2.axis("off")

    sdv_score = sdv_results.get("overall_score", None)
    score_txt  = f"{sdv_score*100:.1f}%" if sdv_score else "N/A"
    good_feats = int((stats_df["mean_diff_pct"] < 5).sum())
    total_feats = len(stats_df)

    summary_lines = [
        "QUALITY SUMMARY",
        "─" * 28,
        f"SDV Overall Score : {score_txt}",
        f"Features < 5% diff : {good_feats}/{total_feats}",
        f"Training rows      : {n_original if n_original is not None else 'N/A'}",
        f"Synthetic rows     : {n_synthetic if n_synthetic is not None else 'N/A'}",
        f"Synthesizer        : {synthesizer_name}",
        "",
        "Score Legend:",
        "  ■ Green  < 5% diff (Excellent)",
        "  ■ Orange < 15% diff (Acceptable)",
        "  ■ Red   ≥ 15% diff (High diff)",
        "",
        "⚠ DISCLAIMER:",
        "High similarity score",
        "means synthetic mirrors",
        "simulated seed data —",
        "NOT real geology.",
        "",
        "Both datasets require",
        "validation against real",
        "field observations.",
    ]

    y_pos = 0.98
    for line in summary_lines:
        weight = "bold" if line in ("QUALITY SUMMARY", "⚠ DISCLAIMER:") else "normal"
        color  = "#D32F2F" if line == "⚠ DISCLAIMER:" else "#212121"
        ax2.text(0.05, y_pos, line, transform=ax2.transAxes,
                 fontsize=8.5, va="top", fontweight=weight, color=color,
                 fontfamily="monospace")
        y_pos -= 0.052

    fig.suptitle(
        "Stage 2 — Synthetic Data Quality Report",
        fontsize=14, fontweight="bold", y=1.01
    )
    plt.tight_layout()

    out_path = OUTPUTS_DIR / "quality_summary.png"
    if save:
        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        logger.info("Quality summary saved → %s", out_path)
    plt.close(fig)
    return out_path


# ---------------------------------------------------------------------------
# 8. Save comparison table to CSV
# ---------------------------------------------------------------------------
def save_comparison_table(stats_df: pd.DataFrame) -> pathlib.Path:
    """Save the descriptive statistics comparison table as CSV."""
    out_path = OUTPUTS_DIR / "statistics_comparison.csv"
    stats_df.to_csv(out_path, index=False)
    logger.info("Comparison table saved → %s", out_path)
    return out_path


# ---------------------------------------------------------------------------
# Main evaluation function
# ---------------------------------------------------------------------------
def run_full_evaluation(
    orig: pd.DataFrame,
    syn: pd.DataFrame,
    metadata=None,
    synthesizer_name: str = "GaussianCopula",
) -> dict:
    """
    Run all quality evaluation tasks and save all outputs.

    Parameters
    ----------
    orig     : original simulated DataFrame (500 rows)
    syn      : synthetic DataFrame (500 rows)
    metadata : SDV SingleTableMetadata (optional; needed for SDV report)

    Returns
    -------
    results : dict with all evaluation outputs and file paths
    """
    logger.info("=" * 65)
    logger.info("STAGE 2 — Quality Evaluation")
    logger.info("=" * 65)

    results = {}

    # 1. Descriptive statistics
    logger.info("[1/6] Computing descriptive statistics comparison…")
    stats_df = compare_statistics(orig, syn)
    results["statistics"] = stats_df

    # 2. SDV quality report
    logger.info("[2/6] Running SDV quality report…")
    if metadata is not None:
        sdv_results = run_sdv_quality_report(orig, syn, metadata)
    else:
        sdv_results = {"sdv_available": False, "error": "No metadata provided"}
    results["sdv_report"] = sdv_results

    # 2b. Zone-level comparison (zone means, ranking, ranges, boundary mass)
    results["zone_statistics"] = compare_zone_statistics(orig, syn)
    results["rock_statistics"] = compare_rock_statistics(orig, syn)

    # 3. Correlation matrices
    logger.info("[3/6] Computing correlation matrices…")
    orig_corr, syn_corr = compute_correlation_matrices(orig, syn)
    results["orig_corr"] = orig_corr
    results["syn_corr"]  = syn_corr
    # Save correlation tables
    orig_corr.to_csv(OUTPUTS_DIR / "original_correlation_matrix.csv")
    syn_corr.to_csv(OUTPUTS_DIR  / "synthetic_correlation_matrix.csv")
    logger.info("Correlation matrices saved to outputs/stage2_plots/")

    # 4. Distribution plots
    logger.info("[4/6] Generating distribution comparison plots…")
    dist_path = plot_distributions(orig, syn)
    results["distribution_plot"] = dist_path

    # 5. Heatmaps
    logger.info("[5/6] Generating correlation heatmaps…")
    heatmap_path = plot_correlation_heatmaps(orig_corr, syn_corr)
    results["heatmap_plot"] = heatmap_path

    # 6. Categorical plots + Quality summary
    logger.info("[6/6] Generating categorical and quality summary plots…")
    cat_path = plot_categorical_distributions(orig, syn)
    results["categorical_plot"] = cat_path

    summary_path = plot_quality_summary(stats_df, sdv_results, n_original=len(orig),
                                        n_synthetic=len(syn), synthesizer_name=synthesizer_name)
    results["quality_summary_plot"] = summary_path

    # 7. Save comparison table
    table_path = save_comparison_table(stats_df)
    results["comparison_table"] = table_path

    # Print summary to console
    _print_evaluation_summary(stats_df, sdv_results)

    return results


# ---------------------------------------------------------------------------
# Console summary printer
# ---------------------------------------------------------------------------
def _print_evaluation_summary(stats_df: pd.DataFrame, sdv_results: dict) -> None:
    """Print a formatted quality summary to stdout."""
    sep = "=" * 68
    print(f"\n{sep}")
    print("  STAGE 2 — QUALITY EVALUATION SUMMARY")
    print(sep)

    sdv_score = sdv_results.get("overall_score")
    if sdv_score:
        print(f"  SDV Overall Quality Score : {sdv_score*100:.2f}%")

    print(f"\n  {'Feature':<35} {'Orig Mean':>10} {'Syn Mean':>10} {'Diff%':>8}")
    print(f"  {'-'*35} {'-'*10} {'-'*10} {'-'*8}")
    for _, row in stats_df.iterrows():
        flag = "  <-- HIGH" if row["mean_diff_pct"] >= 15 else ""
        print(f"  {row['feature']:<35} {row['orig_mean']:>10.3f} "
              f"{row['syn_mean']:>10.3f} {row['mean_diff_pct']:>7.1f}%{flag}")

    good = int((stats_df["mean_diff_pct"] < 5).sum())
    total = len(stats_df)
    print(f"\n  Features with < 5% mean diff: {good}/{total}")

    print(f"""
  LIMITATIONS OF THIS EVALUATION:
  1. We are measuring how well synthetic data mirrors SIMULATED seed
     data — not real geological ground truth.
  2. A high similarity score does not prove geological validity.
  3. CTGAN with 500 training rows may underrepresent minority
     categories (Vizag Shelf: 9%, Pre-feasibility: 9%).
  4. GaussianCopula assumes elliptical marginals — real geological
     grade distributions are often skewed/multimodal.
  5. No terrain, geophysical, or infrastructure constraints are
     modelled — location coordinates are purely statistical.

  DISCLAIMER: All synthetic records must be treated as artificial
  training data augmentation only. Geological validation against
  real field measurements is required before any operational use.
{sep}""")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    orig = pd.read_csv(SIMULATED_CSV)
    syn  = pd.read_csv(SYNTHETIC_CSV)

    run_full_evaluation(orig, syn, metadata=None)
