"""
dashboard/services/generative_status.py
========================================
Stage 2 (Generative AI) status inspector.

Stage 2 is PENDING VERIFICATION: the code exists, but SDV/CTGAN execution has
not been verified in this environment. This module only *inspects* — it reads
source files with `ast` (no import side effects), checks whether SDV/CTGAN are
installed (importlib.util.find_spec, without importing them), and checks for
output files. It never reports Stage 2 as complete.

Connection point for later: GENERATOR_ENTRYPOINT names the existing function.
run_generator() calls it only when SDV is installed.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import pathlib
from typing import Optional

import pandas as pd

from dashboard.services import BASE_DIR

GENERATIVE_DIR = BASE_DIR / "generative_ai"
SYNTHETIC_DIR = BASE_DIR / "data" / "synthetic"
STAGE2_PLOTS_DIR = BASE_DIR / "outputs" / "stage2_plots"
GENERATOR_ENTRYPOINT = ("generative_ai.synthetic_generator", "generate_synthetic_dataset")

MODULE_FILES = ("synthetic_generator.py", "quality_evaluation.py", "data_generator.py")
EXPECTED_OUTPUTS = {
    "synthetic_csv":  SYNTHETIC_DIR / "manganese_synthetic_dataset.csv",
    "synthetic_metadata": SYNTHETIC_DIR / "synthetic_metadata.json",
    "synthesizer_model": SYNTHETIC_DIR / "synthesizer_model.pkl",
    "quality_report": STAGE2_PLOTS_DIR / "stage2_quality_report.json",
}

PENDING_VERIFICATION = "PENDING_VERIFICATION"
OUTPUT_PRESENT_UNVERIFIED = "OUTPUT_PRESENT_UNVERIFIED"
CRITERIA_NOT_MET = "OUTPUT_PRESENT_CRITERIA_NOT_MET"
VERIFIED = "VERIFIED_AGAINST_SIMULATED_SEED"

VERIFICATION_SCOPE = (
    "Verified means the saved synthetic dataset meets every approved Stage 2 acceptance "
    "criterion when compared with the SIMULATED seed dataset. It is not a validation against "
    "real geological data or real manganese deposits."
)


def acceptance_checks(report: dict) -> list[dict]:
    """
    Evaluate the approved Stage 2 acceptance criteria from a saved quality report
    (outputs/stage2_plots/stage2_quality_report.json). Thresholds are identical to
    tests/test_stage2_hierarchical.py. Returns [] when the report lacks the statistics.
    """
    zs, rs = (report or {}).get("zone_statistics") or {}, (report or {}).get("rock_statistics") or {}
    if not zs.get("available") or not rs.get("available"):
        return []
    zones, rocks = zs["zones"], rs["rocks"]
    o_rank, s_rank = zs["orig_ranking"], zs["syn_ranking"]
    wc = rs.get("syn_within_cluster_corr_grade_iron") or {}
    corr_o, corr_s = rs["orig_corr_grade_prospectivity"], rs["syn_corr_grade_prospectivity"]
    gap = rs.get("syn_grade_gap_share_pct")

    def chk(name, threshold, value, passed):
        return {"criterion": name, "threshold": threshold, "value": value, "passed": bool(passed)}

    return [
        chk("Zone counts equal original", "exact", {z: v["syn_n"] for z, v in zones.items()},
            all(v["orig_n"] == v["syn_n"] for v in zones.values())),
        chk("Zone mean grade within 3 SE", "5/5 zones", f"{sum(v['within_3se'] for v in zones.values())}/5",
            all(v["within_3se"] for v in zones.values())),
        chk("Top zone matches original", o_rank[0], s_rank[0], s_rank[0] == o_rank[0]),
        chk("Middle two zones match original", "same set", s_rank[1:3], set(s_rank[1:3]) == set(o_rank[1:3])),
        chk("Bottom two zones match original", "same set", s_rank[-2:], set(s_rank[-2:]) == set(o_rank[-2:])),
        chk("Zone-ranking Spearman", ">= 0.8", zs["spearman_zone_mean_rank"], zs["spearman_zone_mean_rank"] >= 0.8),
        chk("High-grade share difference", "within ±0.12",
            max(abs(v.get("high_share_diff", 1.0)) for v in zones.values()),
            all(abs(v.get("high_share_diff", 1.0)) <= 0.12 for v in zones.values())),
        chk("Coordinates inside zone ranges", "100 %", zs["coords_inside_orig_zone_range_pct"],
            zs["coords_inside_orig_zone_range_pct"] >= 100.0),
        chk("Rows outside zone ranges", "0", zs["rows_outside_orig_zone_ranges"], zs["rows_outside_orig_zone_ranges"] == 0),
        chk("Boundary mass", "<= 2 %", zs["boundary_mass_pct"], zs["boundary_mass_pct"] <= 2.0),
        chk("Grade share in empty gap", "<= 1 %", gap, gap is not None and gap <= 1.0),
        chk("Grade KS statistic", "<= 0.122", rs["grade_ks_stat"], rs["grade_ks_stat"] <= 0.122),
        chk("Grade-prospectivity correlation", f"{corr_o:.3f} ± 0.10", corr_s, abs(corr_s - corr_o) <= 0.10),
        chk("Within-cluster grade-iron correlation", "<= -0.8 (both)", wc,
            len(wc) == 2 and all(v <= -0.8 for v in wc.values())),
        chk("Rock magnetic means within 3 SE", "7/7", f"{sum(v['magnetic_within_3se'] for v in rocks.values())}/{len(rocks)}",
            all(v["magnetic_within_3se"] for v in rocks.values())),
        chk("Rock prospectivity means within 3 SE", "7/7",
            f"{sum(v['prospectivity_within_3se'] for v in rocks.values())}/{len(rocks)}",
            all(v["prospectivity_within_3se"] for v in rocks.values())),
        chk("High-magnetic rock group correlation", ">= 0.7", rs["syn_corr_highmag_group_magnetic"],
            (rs["syn_corr_highmag_group_magnetic"] or 0) >= 0.7),
    ]


def _module_summary(path: pathlib.Path) -> dict:
    info = {"file": f"generative_ai/{path.name}", "exists": path.exists(), "functions": [], "docstring": ""}
    if not path.exists():
        return info
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError) as exc:
        info["error"] = str(exc)
        return info
    info["docstring"] = (ast.get_docstring(tree) or "").strip().split("\n\n")[0]
    info["functions"] = [
        {"name": n.name, "doc": (ast.get_docstring(n) or "").strip().split("\n")[0]}
        for n in tree.body if isinstance(n, ast.FunctionDef)
    ]
    info["lines"] = len(path.read_text(encoding="utf-8").splitlines())
    return info


def dependency_status() -> dict:
    return {name: importlib.util.find_spec(name) is not None for name in ("sdv", "ctgan")}


def _read_json(path: pathlib.Path) -> Optional[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def stage2_status() -> dict:
    deps = dependency_status()
    outputs = {k: p.exists() for k, p in EXPECTED_OUTPUTS.items()}
    plots = sorted(p.name for p in STAGE2_PLOTS_DIR.glob("*.png")) if STAGE2_PLOTS_DIR.exists() else []
    meta = _read_json(EXPECTED_OUTPUTS["synthetic_metadata"]) or {}
    report = _read_json(EXPECTED_OUTPUTS["quality_report"]) or {}
    checks = acceptance_checks(report) if outputs["synthetic_csv"] else []
    consistent = bool(meta) and report.get("strategy") == meta.get("strategy") \
        and report.get("n_synthetic") == meta.get("n_synthetic_rows")
    reasons = []
    if not outputs["synthetic_csv"]:
        status = PENDING_VERIFICATION
        reasons.append("No synthetic dataset found in data/synthetic/ — generation has not been executed.")
    elif not checks or not consistent:
        status = OUTPUT_PRESENT_UNVERIFIED
        reasons.append("A synthetic CSV exists, but no matching quality report with acceptance statistics was found.")
    elif all(c["passed"] for c in checks):
        status = VERIFIED
        reasons.append(f"All {len(checks)} acceptance criteria are met by the saved dataset "
                       f"(strategy: {meta.get('strategy')}).")
        reasons.append(VERIFICATION_SCOPE)
    else:
        status = CRITERIA_NOT_MET
        failed = [c["criterion"] for c in checks if not c["passed"]]
        reasons.append(f"{len(failed)} acceptance criteria are not met: {', '.join(failed)}.")
    if not deps["sdv"]:
        reasons.append("SDV is not installed in this environment; generation runs in the separate "
                       "Stage 2 virtual environment (mn-stage2).")
    if not deps["ctgan"]:
        reasons.append("CTGAN is not installed here; the optional CTGAN comparison has not been run.")
    return {
        "status": status,
        "is_complete": status == VERIFIED,
        "strategy": meta.get("strategy"),
        "checks": checks,
        "scope": VERIFICATION_SCOPE,
        "dependencies": deps,
        "can_generate": deps["sdv"],
        "modules": [_module_summary(GENERATIVE_DIR / f) for f in MODULE_FILES],
        "outputs": outputs,
        "plots": plots,
        "reasons": reasons,
        "entrypoint": ".".join(GENERATOR_ENTRYPOINT),
    }


def load_synthetic_preview(n: int = 50) -> Optional[pd.DataFrame]:
    path = EXPECTED_OUTPUTS["synthetic_csv"]
    if not path.exists():
        return None
    try:
        return pd.read_csv(path, nrows=n)
    except Exception:
        return None


def load_quality_report() -> Optional[dict]:
    path = EXPECTED_OUTPUTS["quality_report"]
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def run_generator(n_records: int = 500):
    """Call the existing Stage 2 generator. Only allowed when SDV is installed."""
    if not dependency_status()["sdv"]:
        raise RuntimeError("SDV is not installed; Stage 2 generation is unavailable.")
    module = importlib.import_module(GENERATOR_ENTRYPOINT[0])
    return getattr(module, GENERATOR_ENTRYPOINT[1])(n_records=n_records, use_ctgan=False)
