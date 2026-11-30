"""
agents/data_validation_agent.py
================================
Agent 1 — Data Validation Agent

Validates the incoming dataset for:
  - Required columns (schema check)
  - Data types
  - Missing values
  - Duplicate rows
  - Value ranges
  - Logical consistency rules
  - Minimum row count

This agent is CRITICAL — if validation fails, the pipeline stops.
"""

import logging
from typing import Any

import numpy as np
import pandas as pd

from agents.base_agent import BaseAgent, ValidationError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema definition
# ---------------------------------------------------------------------------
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
]

NUMERIC_COLUMNS = [
    "latitude", "longitude", "depth_to_ore_m", "iron_content_pct",
    "manganese_grade_pct", "magnetic_intensity_nT", "prospectivity_score",
    "estimated_tonnage_Mt", "resource_uncertainty_pct",
    "predicted_production_kt_yr", "expected_demand_kt_yr",
]

RANGE_RULES = {
    "latitude":                   (8.0,   36.0),
    "longitude":                  (68.0,  98.0),
    "depth_to_ore_m":             (0.0,  350.0),
    "iron_content_pct":           (0.0,   60.0),
    "manganese_grade_pct":        (0.0,   65.0),
    "magnetic_intensity_nT":      (0.0,  800.0),
    "prospectivity_score":        (0.0,  100.0),
    "estimated_tonnage_Mt":       (0.0,  700.0),
    "resource_uncertainty_pct":   (0.0,  100.0),
    "predicted_production_kt_yr": (0.0,  8000.0),
    "expected_demand_kt_yr":      (0.0,  5000.0),
}

VALID_CATEGORIES = {
    "geological_zone": {
        "Bastar_Craton", "Eastern_Ghats_Belt", "Dhalbhum_Formation",
        "Chindwara_Belt", "Vizag_Shelf",
    },
    "rock_type": {
        "Banded Iron Formation (BIF)", "Laterite", "Ferruginous Quartzite",
        "Gondite", "Phyllite with Mn-oxide", "Metasediment", "Gneiss",
    },
    "exploration_stage": {
        "Greenfield", "Prospect", "Scout Drilling",
        "Advanced Drilling", "Pre-feasibility",
    },
}

MIN_ROWS = 10   # Minimum acceptable dataset size


class DataValidationAgent(BaseAgent):
    """
    Validates dataset schema, types, ranges, consistency, and completeness.

    Outputs dict keys:
      is_valid             : bool  — overall pass/fail
      total_rows           : int
      total_columns        : int
      missing_columns      : list[str]
      missing_value_counts : dict   — col → count
      duplicate_rows       : int
      range_violations     : dict   — col → {"count": int, "pct": float}
      category_violations  : dict   — col → {"count": int, "invalid": list}
      logic_violations     : list[str]
      validation_warnings  : list[str]
      critical_errors      : list[str]
      quality_score        : float  — 0.0–100.0
    """

    def __init__(self):
        super().__init__(name="Data Validation Agent", critical=True)

    # ------------------------------------------------------------------
    # REAL_BHARVELI mode (additive; the simulated _run() below is unchanged)
    # ------------------------------------------------------------------
    REAL_REQUIRED = ("target_id", "score", "centroid_lon", "centroid_lat")
    REAL_SUPPORTED = ("score", "uncertainty", "area_ha", "dist_to_known_working_m",
                      "surface_analogue_score", "geologic_setting_score", "shap_drivers")

    def _run_real(self, inputs: dict) -> dict:
        """
        Independent second validation of the adapter's real target records.
        Quality score = 100 − 5×adapter ERRORs (cap 40) − 0.5×WARNINGs (cap 20)
                        − 10×failed team QC checks − 10×(1 − mean completeness of supported fields).
        """
        import math
        targets = inputs.get("real_targets") or []
        issues = inputs.get("adapter_issues") or []
        ctx = inputs.get("real_context") or {}
        prov = inputs.get("provenance") or {}
        critical, warnings, range_viol, logic = [], [], {}, []

        if not targets:
            msg = "No real targets supplied by the Bharveli adapter."
            raise ValidationError(msg)
        ids = [t.get("target_id") for t in targets]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            critical.append(f"Duplicate target IDs after adapter: {dupes}")
        missing_req = sorted({f for t in targets for f in self.REAL_REQUIRED if t.get(f) is None})
        if missing_req:
            critical.append(f"Required fields missing: {missing_req}")
        if not prov.get("source_sha256"):
            warnings.append("Source checksum missing — provenance incomplete.")

        def ok(v):
            return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
        for f, lo, hi in (("score", 0, 1), ("uncertainty", 0, 1), ("surface_analogue_score", 0, 1),
                          ("geologic_setting_score", 0, 1), ("area_ha", 1e-9, None),
                          ("dist_to_known_working_m", 0, None)):
            bad = [t["target_id"] for t in targets if ok(t.get(f)) and
                   (t[f] < lo or (hi is not None and t[f] > hi))]
            if bad:
                range_viol[f] = {"count": len(bad), "targets": bad}
        for t in targets:
            if ok(t.get("score_max")) and ok(t.get("score")) and t["score_max"] < t["score"]:
                logic.append(f"{t['target_id']}: score_max < score")
            rel = t.get("area_consistency_rel_diff")
            if rel is not None and rel > 0.25:
                logic.append(f"{t['target_id']}: polygon area differs from area_ha by {rel:.0%}")

        completeness = {f: round(sum(1 for t in targets if (t.get(f) if f == "shap_drivers" else ok(t.get(f))))
                                 / len(targets) * 100, 1) for f in self.REAL_SUPPORTED}
        missing_counts = {f: len(targets) - round(v * len(targets) / 100) for f, v in completeness.items() if v < 100}
        prio_rank = {"high": 3, "medium": 2, "low": 1}
        by_prio = {}
        for t in targets:
            by_prio.setdefault(t.get("priority"), []).append(t["score"])
        prio_consistent = all(min(by_prio.get(a, [1])) >= max(by_prio.get(b, [0]))
                              for a in prio_rank for b in prio_rank if prio_rank[a] > prio_rank[b])
        n_err = sum(1 for i in issues if i["severity"] == "ERROR")
        n_warn = sum(1 for i in issues if i["severity"] == "WARNING")
        failed_qc = ctx.get("team_qc_failed") or {}
        mean_comp = sum(completeness.values()) / len(completeness) / 100
        penalty = min(40, 5 * n_err) + min(20, 0.5 * n_warn) + 10 * len(failed_qc) + 10 * (1 - mean_comp) \
            + 2 * sum(v["count"] for v in range_viol.values()) + 2 * len(logic)
        quality = round(max(0.0, 100 - penalty), 1)
        for k, v in failed_qc.items():
            warnings.append(f"Team QC check FAILED: {k} — {v}")
        if range_viol:
            warnings.append(f"Range violations: {sorted(range_viol)}")
        if critical:
            raise ValidationError("; ".join(critical))

        unavailable = inputs.get("unavailable_evidence") or {}
        evidence = {"prospectivity_score": "AVAILABLE", "model_uncertainty": "AVAILABLE",
                    "geologic_setting_score": "AVAILABLE", "surface_analogue_score": "AVAILABLE",
                    "shap_feature_contributions": "AVAILABLE" if completeness["shap_drivers"] else "UNAVAILABLE",
                    "target_polygons": "AVAILABLE", "distance_to_known_working": "AVAILABLE",
                    **{k: "UNAVAILABLE" for k in unavailable}}
        return {
            "data_mode": "REAL_BHARVELI",
            "is_valid": True,
            "total_rows": len(targets),
            "total_columns": len(self.REAL_SUPPORTED) + len(self.REAL_REQUIRED),
            "missing_columns": [],
            "missing_value_counts": missing_counts,
            "duplicate_rows": len(dupes),
            "range_violations": range_viol,
            "category_violations": {},
            "logic_violations": logic,
            "validation_warnings": warnings,
            "critical_errors": [],
            "quality_score": quality,
            "quality_score_method": "100 − 5×ERRORs(cap 40) − 0.5×WARNINGs(cap 20) − 10×failed team QC − "
                                    "10×(1 − completeness) − 2×range violations − 2×logic violations",
            "field_completeness_pct": completeness,
            "adapter_issue_counts": {"ERROR": n_err, "WARNING": n_warn},
            "adapter_excluded_targets": inputs.get("adapter_excluded") or [],
            "priority_order_consistent_with_score": prio_consistent,
            "team_qc": {"overall": ctx.get("team_qc_overall"), "failed": failed_qc},
            "evidence_availability": evidence,
            "unavailable_evidence": unavailable,
            "validated_targets": targets,
            "valid_target_ids": ids,
            "provenance_checked": {"source_sha256": prov.get("source_sha256"), "model_version": prov.get("model_version"),
                                   "dataset_version": prov.get("dataset_version")},
            "agent_status": "SUCCESS",
            "agent_warnings": warnings,
        }

    def _run(self, inputs: dict) -> dict:
        df = self._get_dataframe(inputs)
        outputs = {
            "is_valid":             True,
            "total_rows":           len(df),
            "total_columns":        len(df.columns),
            "missing_columns":      [],
            "missing_value_counts": {},
            "duplicate_rows":       0,
            "range_violations":     {},
            "category_violations":  {},
            "logic_violations":     [],
            "validation_warnings":  [],
            "critical_errors":      [],
            "quality_score":        100.0,
        }

        penalty = 0.0  # Accumulated quality deduction

        # 1. Minimum row count
        if len(df) < MIN_ROWS:
            msg = f"Dataset has only {len(df)} rows — minimum required is {MIN_ROWS}."
            outputs["critical_errors"].append(msg)
            outputs["is_valid"] = False
            raise ValidationError(msg)

        # 2. Schema — required columns
        missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        outputs["missing_columns"] = missing_cols
        if missing_cols:
            msg = f"Missing required columns: {missing_cols}"
            outputs["critical_errors"].append(msg)
            outputs["is_valid"] = False
            raise ValidationError(msg)

        # 3. Data types — coerce numerics, flag non-numeric
        for col in NUMERIC_COLUMNS:
            converted = pd.to_numeric(df[col], errors="coerce")
            bad_count = converted.isna().sum() - df[col].isna().sum()
            if bad_count > 0:
                msg = f"Column '{col}' has {bad_count} non-numeric values."
                outputs["validation_warnings"].append(msg)
                penalty += 5.0

        # 4. Missing values
        null_counts = df[REQUIRED_COLUMNS].isnull().sum()
        outputs["missing_value_counts"] = {
            col: int(cnt) for col, cnt in null_counts.items() if cnt > 0
        }
        total_null_pct = null_counts.sum() / (len(df) * len(REQUIRED_COLUMNS)) * 100
        if total_null_pct > 0:
            penalty += min(total_null_pct * 2, 20.0)
            outputs["validation_warnings"].append(
                f"{null_counts.sum()} missing values across required columns "
                f"({total_null_pct:.2f}%)."
            )

        # 5. Duplicate rows
        dup_count = int(df.duplicated().sum())
        outputs["duplicate_rows"] = dup_count
        if dup_count > 0:
            penalty += min(dup_count / len(df) * 50, 10.0)
            outputs["validation_warnings"].append(
                f"{dup_count} duplicate rows detected ({dup_count/len(df)*100:.1f}%)."
            )

        # 6. Value range checks
        for col, (lo, hi) in RANGE_RULES.items():
            if col not in df.columns:
                continue
            series = pd.to_numeric(df[col], errors="coerce")
            out_of_range = ((series < lo) | (series > hi)).sum()
            if out_of_range > 0:
                pct = round(out_of_range / len(df) * 100, 2)
                outputs["range_violations"][col] = {"count": int(out_of_range), "pct": pct}
                penalty += min(pct, 5.0)
                outputs["validation_warnings"].append(
                    f"Column '{col}': {out_of_range} values outside [{lo}, {hi}]."
                )

        # 7. Categorical validity
        for col, valid_set in VALID_CATEGORIES.items():
            if col not in df.columns:
                continue
            invalid_mask = ~df[col].astype(str).isin(valid_set)
            invalid_count = int(invalid_mask.sum())
            if invalid_count > 0:
                invalid_vals = list(df.loc[invalid_mask, col].unique()[:5])
                outputs["category_violations"][col] = {
                    "count": invalid_count,
                    "invalid_sample": invalid_vals,
                }
                penalty += 5.0
                outputs["validation_warnings"].append(
                    f"Column '{col}': {invalid_count} invalid category values."
                )

        # 8. Logical consistency rules
        logic_issues = []

        # supply_risk_flag should match demand > production
        if {"supply_risk_flag", "expected_demand_kt_yr",
                "predicted_production_kt_yr"}.issubset(df.columns):
            expected_flag = (
                pd.to_numeric(df["expected_demand_kt_yr"], errors="coerce") >
                pd.to_numeric(df["predicted_production_kt_yr"], errors="coerce")
            ).astype(float)
            actual_flag = pd.to_numeric(df["supply_risk_flag"], errors="coerce")
            mismatch = (expected_flag.fillna(0) != actual_flag.fillna(0)).sum()
            if mismatch > 0:
                logic_issues.append(
                    f"{mismatch} rows: supply_risk_flag inconsistent with "
                    "expected_demand_kt_yr > predicted_production_kt_yr."
                )
                penalty += min(mismatch / len(df) * 20, 5.0)

        # Manganese grade should be < 65 % (physical upper limit)
        if "manganese_grade_pct" in df.columns:
            over_limit = (pd.to_numeric(df["manganese_grade_pct"], errors="coerce") > 62).sum()
            if over_limit > 0:
                logic_issues.append(
                    f"{over_limit} records have Mn grade > 62% — geologically improbable."
                )
                penalty += 3.0

        outputs["logic_violations"] = logic_issues

        # 9. Final quality score
        outputs["quality_score"] = round(max(0.0, 100.0 - penalty), 2)

        # Critical threshold: quality < 50 % halts pipeline
        if outputs["quality_score"] < 50.0:
            msg = (
                f"Dataset quality score {outputs['quality_score']}% is below the "
                "50% critical threshold. Pipeline halted."
            )
            outputs["critical_errors"].append(msg)
            outputs["is_valid"] = False
            raise ValidationError(msg)

        self.logger.info(
            "Validation complete. Quality score: %.1f%% | Warnings: %d | Errors: %d",
            outputs["quality_score"],
            len(outputs["validation_warnings"]),
            len(outputs["critical_errors"]),
        )
        return outputs

    # ------------------------------------------------------------------
    def _get_dataframe(self, inputs: dict) -> pd.DataFrame:
        if "dataframe" in inputs:
            return inputs["dataframe"]
        if "dataset_path" in inputs:
            return pd.read_csv(inputs["dataset_path"])
        raise ValidationError("No 'dataframe' or 'dataset_path' found in inputs.")
