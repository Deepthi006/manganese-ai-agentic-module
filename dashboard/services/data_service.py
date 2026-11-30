"""
dashboard/services/data_service.py
===================================
Dataset loading, upload parsing, profiling and validation.

Validation is delegated to the existing Stage 3 DataValidationAgent —
no validation rules are re-implemented here.
"""

from __future__ import annotations

import io
import json
import pathlib

import pandas as pd

from dashboard.services import BASE_DIR
from agents import DataValidationAgent
from agents.base_agent import AgentError, ValidationError
from agents.data_validation_agent import NUMERIC_COLUMNS, REQUIRED_COLUMNS

DEFAULT_DATASET = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"
METADATA_PATH = BASE_DIR / "data" / "simulated" / "dataset_metadata.json"
MAX_UPLOAD_MB = 50


class DatasetLoadError(Exception):
    """Raised when a dataset cannot be loaded or parsed."""


def load_default_dataset(path: pathlib.Path = DEFAULT_DATASET) -> pd.DataFrame:
    path = pathlib.Path(path)
    if not path.exists():
        raise DatasetLoadError(
            f"Default dataset not found at {path}. Run data_generation/simulate_dataset.py."
        )
    try:
        return pd.read_csv(path)
    except Exception as exc:  # pragma: no cover - corrupt file
        raise DatasetLoadError(f"Could not read {path.name}: {exc}") from exc


def load_dataset_metadata(path: pathlib.Path = METADATA_PATH) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def parse_uploaded_file(name: str, content: bytes) -> pd.DataFrame:
    """Parse an uploaded CSV or JSON file into a DataFrame."""
    if not content:
        raise DatasetLoadError("Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise DatasetLoadError(f"File exceeds {MAX_UPLOAD_MB} MB limit.")
    suffix = pathlib.Path(name).suffix.lower()
    try:
        if suffix == ".csv":
            df = pd.read_csv(io.BytesIO(content))
        elif suffix == ".json":
            payload = json.loads(content.decode("utf-8"))
            if isinstance(payload, dict):
                for key in ("records", "data", "rows"):
                    if isinstance(payload.get(key), list):
                        payload = payload[key]
                        break
            if isinstance(payload, list):
                df = pd.DataFrame(payload)
            elif isinstance(payload, dict):
                df = pd.DataFrame(payload)   # column-oriented {col: [..]}
            else:
                raise DatasetLoadError("JSON must be a list of records or a column mapping.")
        else:
            raise DatasetLoadError(f"Unsupported file type '{suffix}'. Upload .csv or .json.")
    except DatasetLoadError:
        raise
    except (ValueError, UnicodeDecodeError, pd.errors.ParserError) as exc:
        raise DatasetLoadError(f"Could not parse {name}: {exc}") from exc
    if df.empty or len(df.columns) == 0:
        raise DatasetLoadError("Parsed dataset contains no rows or columns.")
    return df


def dataset_provenance(df: pd.DataFrame, origin: str) -> dict:
    """Describe where the data came from. origin: 'default' or an uploaded filename."""
    values = sorted(df["data_source"].astype(str).unique()) if "data_source" in df.columns else []
    is_sim = values == ["SIMULATED"]
    if origin == "default":
        label = "SIMULATED" if is_sim else "DEFAULT (data_source not SIMULATED)"
    else:
        label = f"UPLOADED: {origin}" + (" (labelled SIMULATED)" if is_sim else "")
    return {"origin": origin, "label": label, "data_source_values": values, "is_simulated": is_sim}


def profile_dataset(df: pd.DataFrame) -> dict:
    """Rows, columns, dtypes, missing values, duplicates and schema coverage."""
    dtypes = pd.DataFrame({
        "column": df.columns,
        "dtype": [str(t) for t in df.dtypes],
        "non_null": df.notna().sum().values,
        "missing": df.isna().sum().values,
        "unique": [df[c].nunique(dropna=True) for c in df.columns],
    })
    dtypes["missing_pct"] = (dtypes["missing"] / max(len(df), 1) * 100).round(2)
    dup_rows = int(df.duplicated().sum())
    dup_ids = int(df["location_id"].duplicated().sum()) if "location_id" in df.columns else None
    return {
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "dtypes": dtypes,
        "total_missing": int(df.isna().sum().sum()),
        "duplicate_rows": dup_rows,
        "duplicate_location_ids": dup_ids,
        "missing_required_columns": [c for c in REQUIRED_COLUMNS if c not in df.columns],
        "duplicate_row_preview": df[df.duplicated(keep=False)].head(20),
    }


def validate_dataset(df: pd.DataFrame) -> dict:
    """Run the existing Stage 3 DataValidationAgent and return a plain dict."""
    agent = DataValidationAgent()
    try:
        result = agent.run({"dataframe": df})
        return {
            "status": result.status,
            "is_valid": bool(result.outputs.get("is_valid", False)) and result.is_ok(),
            "outputs": result.outputs,
            "errors": result.errors,
            "duration_s": result.duration_s,
        }
    except (ValidationError, AgentError) as exc:
        return {"status": "FAILED", "is_valid": False, "outputs": {}, "errors": [str(exc)],
                "duration_s": None}


def processed_dataset(df: pd.DataFrame, decision_report: dict | None = None) -> pd.DataFrame:
    """
    Processed copy for download: numeric columns coerced, text trimmed and,
    when a Stage 5 report for the same locations is available, the Stage 5
    scores joined on location_id (no recalculation).
    """
    out = df.copy()
    for col in NUMERIC_COLUMNS:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    for col in out.select_dtypes(include="object").columns:
        out[col] = out[col].astype(str).str.strip()
    if decision_report and "location_id" in out.columns:
        scores = pd.DataFrame([
            {"location_id": t["location_id"], "stage5_rank": t["rank"],
             "strategic_priority_score": t["strategic_priority_score"],
             "geological_prospectivity_score": t["geological_prospectivity_score"],
             "stage5_final_tier": t["final_tier"],
             "human_review_required": t["human_review_required"],
             "drilling_authorised": t["drilling_authorised"]}
            for t in decision_report.get("ranked_targets", [])
        ])
        if not scores.empty:
            out = out.merge(scores, on="location_id", how="left")
    return out


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")
