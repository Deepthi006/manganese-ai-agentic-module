"""
decision_engine/inputs.py
==========================
Stage 5 — Load and verify inputs from a Stage 4 orchestration result.

The Decision Engine never re-implements the Stage 3 agents. It consumes the
actual agent outputs stored in a Stage 4 `pipeline_result`:

  pipeline_steps.step1_validation.outputs      (DataValidationAgent)
  pipeline_steps.step2_geological.outputs      (GeologicalAnalysisAgent)
  pipeline_steps.step2_resource.outputs        (ResourceAssessmentAgent)
  pipeline_steps.step2_risk.outputs            (ProductionRiskAgent)
  pipeline_steps.step3_decision.outputs        (ExplorationDecisionAgent — comparison only)

Columns that exist only in the dataset (prospectivity_score, rock_type) are
taken from the dataset CSV / DataFrame, and cross-checked against agent outputs.
"""

from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

BASE_DIR        = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_DATASET = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"


def project_relative(path) -> str:
    """Portable path for reports: POSIX path relative to the project root when inside it, else as given."""
    p = pathlib.Path(path)
    try:
        return p.resolve().relative_to(BASE_DIR.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


def resolve_recorded_path(recorded: str) -> pathlib.Path:
    """
    Resolve a dataset path recorded in a saved Stage 4 report on any machine:
    relative paths are resolved against the project root; an absolute path from another
    computer (e.g. C:\\Users\\...\\data\\simulated\\x.csv) that does not exist here is mapped to
    the same 'data/...' location inside this project when that file exists.
    """
    raw = str(recorded)
    pure = pathlib.PureWindowsPath(raw) if "\\" in raw or ":" in raw[:3] else pathlib.PurePosixPath(raw)
    if not pure.is_absolute():
        return BASE_DIR.joinpath(*pure.parts)
    if pathlib.Path(raw).exists():
        return pathlib.Path(raw)
    parts = pure.parts
    if "data" in parts:
        candidate = BASE_DIR.joinpath(*parts[parts.index("data"):])
        if candidate.exists():
            return candidate
    return pathlib.Path(raw)

REQUIRED_STEPS = ("step1_validation", "step2_geological", "step2_resource", "step2_risk")
OPTIONAL_STEPS = ("step3_decision", "step4_recommendation")

REQUIRED_DATASET_COLUMNS = (
    "location_id", "geological_zone", "rock_type", "exploration_stage",
    "manganese_grade_pct", "prospectivity_score", "estimated_tonnage_Mt",
    "resource_uncertainty_pct", "predicted_production_kt_yr",
    "expected_demand_kt_yr", "supply_risk_flag",
)

REQUIRED_OUTPUT_KEYS = {
    "step2_geological": ("zone_ranking", "rock_type_summary", "anomalous_records"),
    "step2_resource":   ("location_assessments", "portfolio_summary", "resource_category_counts"),
    "step2_risk":       ("location_risks", "risk_summary", "risk_level_counts"),
}

RESOURCE_FIELDS = ("location_id", "contained_mn_Mt", "adjusted_tonnage_Mt",
                   "resource_category", "confidence_factor", "economic_potential")
RISK_FIELDS = ("location_id", "risk_score", "risk_level", "supply_gap_kt_yr",
               "supply_surplus_kt_yr", "production_coverage_pct")


class DecisionInputError(Exception):
    """Raised when Stage 4 results are missing, failed, or inconsistent."""


@dataclass
class DecisionInputs:
    run_id:            str
    stage4_status:     str
    dataset_path:      str
    locations:         pd.DataFrame          # one row per location, merged
    validation:        dict
    geological:        dict
    resource:          dict
    risk:              dict
    decision_stage4:   dict = field(default_factory=dict)   # may be empty
    data_source_values: list = field(default_factory=list)


# ---------------------------------------------------------------------------
def load_stage4_report(path: str | pathlib.Path) -> dict:
    """Load a saved Stage 4 orchestration report JSON."""
    path = pathlib.Path(path)
    if not path.exists():
        raise DecisionInputError(f"Stage 4 report not found: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _step_outputs(pipeline_result: dict, step: str, required: bool) -> dict:
    steps = pipeline_result.get("pipeline_steps", {})
    if step not in steps:
        if required:
            raise DecisionInputError(f"Stage 4 result is missing required step '{step}'.")
        return {}
    data = steps[step]
    if data.get("status") not in ("SUCCESS", "PARTIAL"):
        if required:
            raise DecisionInputError(
                f"Stage 4 step '{step}' has status {data.get('status')!r}; "
                f"errors: {data.get('errors')}"
            )
        return {}
    outputs = data.get("outputs") or {}
    for key in REQUIRED_OUTPUT_KEYS.get(step, ()):
        if key not in outputs:
            raise DecisionInputError(f"Stage 4 step '{step}' outputs lack key '{key}'.")
    return outputs


def build_inputs(
    pipeline_result: dict,
    dataframe: Optional[pd.DataFrame] = None,
    dataset_path: Optional[str | pathlib.Path] = None,
) -> DecisionInputs:
    """
    Extract and cross-check all inputs the engine needs from a Stage 4 result.

    The dataset is taken from (in priority order): `dataframe`, `dataset_path`,
    the dataset path recorded in the Stage 4 report, the default simulated CSV.
    Only rows whose location_id appears in the agent outputs are used, so a
    Stage 4 run on a subset (e.g. 50 rows) stays consistent.
    """
    if not isinstance(pipeline_result, dict):
        raise DecisionInputError("pipeline_result must be a dict.")
    status = pipeline_result.get("status")
    if status not in ("SUCCESS", "PARTIAL"):
        raise DecisionInputError(
            f"Stage 4 pipeline status is {status!r} (error: {pipeline_result.get('error')}). "
            "Decision Engine requires a successful Stage 4 run."
        )

    validation = _step_outputs(pipeline_result, "step1_validation", True)
    if validation.get("is_valid") is False:
        raise DecisionInputError("Stage 4 data validation reported is_valid=False.")
    geological = _step_outputs(pipeline_result, "step2_geological", True)
    resource   = _step_outputs(pipeline_result, "step2_resource", True)
    risk       = _step_outputs(pipeline_result, "step2_risk", True)
    decision   = _step_outputs(pipeline_result, "step3_decision", False)

    # ── Dataset ─────────────────────────────────────────────────────────
    if dataframe is not None:
        df = dataframe.copy()
        ds_path = "<in-memory>"
    else:
        recorded = pipeline_result.get("final_report", {}).get("report_metadata", {}).get("dataset")
        if dataset_path:
            path = pathlib.Path(dataset_path)
        elif recorded and recorded != "<in-memory>":
            path = resolve_recorded_path(recorded)
        else:
            path = DEFAULT_DATASET
        if not path.exists():
            raise DecisionInputError(f"Dataset not found: {path}")
        df = pd.read_csv(path)
        ds_path = project_relative(path)

    missing = [c for c in REQUIRED_DATASET_COLUMNS if c not in df.columns]
    if missing:
        raise DecisionInputError(f"Dataset is missing required columns: {missing}")

    res_df = pd.DataFrame(resource["location_assessments"])
    risk_df = pd.DataFrame(risk["location_risks"])
    for name, frame, fields in (("resource", res_df, RESOURCE_FIELDS), ("risk", risk_df, RISK_FIELDS)):
        if frame.empty:
            raise DecisionInputError(f"{name} agent produced no per-location records.")
        absent = [f for f in fields if f not in frame.columns]
        if absent:
            raise DecisionInputError(f"{name} agent records lack fields: {absent}")

    res_ids, risk_ids = set(res_df["location_id"]), set(risk_df["location_id"])
    if res_ids != risk_ids:
        raise DecisionInputError(
            "Resource and risk agent outputs cover different locations "
            f"({len(res_ids ^ risk_ids)} mismatched ids)."
        )

    df["location_id"] = df["location_id"].astype(str)
    if df["location_id"].duplicated().any():
        raise DecisionInputError("Dataset has duplicate location_id values.")
    df = df[df["location_id"].isin(res_ids)]
    not_in_dataset = res_ids - set(df["location_id"])
    if not_in_dataset:
        raise DecisionInputError(
            f"{len(not_in_dataset)} agent location_ids not found in dataset "
            f"(e.g. {sorted(not_in_dataset)[:3]})."
        )

    base_cols = list(REQUIRED_DATASET_COLUMNS) + [
        c for c in ("depth_to_ore_m", "iron_content_pct", "magnetic_intensity_nT", "data_source")
        if c in df.columns
    ]
    merged = (
        df[base_cols]
        .merge(res_df[list(RESOURCE_FIELDS)], on="location_id", how="left", validate="one_to_one")
        .merge(risk_df[list(RISK_FIELDS)], on="location_id", how="left", validate="one_to_one")
    )
    numeric = ["manganese_grade_pct", "prospectivity_score", "estimated_tonnage_Mt",
               "resource_uncertainty_pct", "predicted_production_kt_yr", "expected_demand_kt_yr",
               "contained_mn_Mt", "adjusted_tonnage_Mt", "confidence_factor",
               "risk_score", "supply_gap_kt_yr", "supply_surplus_kt_yr", "production_coverage_pct"]
    for col in numeric:
        merged[col] = pd.to_numeric(merged[col], errors="coerce")

    # Cross-check: resource agent grade must match dataset grade.
    res_grade = res_df.set_index("location_id")["manganese_grade_pct"]
    diff = (merged.set_index("location_id")["manganese_grade_pct"] - res_grade).abs()
    if (diff > 1e-3).any():
        raise DecisionInputError(
            "Dataset manganese_grade_pct does not match Resource Assessment Agent outputs — "
            "the Stage 4 report was produced from a different dataset."
        )

    merged = merged.sort_values("location_id").reset_index(drop=True)
    data_sources = sorted(df["data_source"].astype(str).unique()) if "data_source" in df.columns else []

    return DecisionInputs(
        run_id=str(pipeline_result.get("run_id", "unknown")),
        stage4_status=status,
        dataset_path=ds_path,
        locations=merged,
        validation=validation,
        geological=geological,
        resource=resource,
        risk=risk,
        decision_stage4=decision,
        data_source_values=data_sources,
    )
