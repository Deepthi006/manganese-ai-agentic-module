"""
dashboard/state.py
===================
Session-state helpers. The analysis bundle shown on every page is either the
latest saved Stage 4/5 reports (loaded once, cached) or the result of a live
run from the Control Centre (per session).
"""

from __future__ import annotations

import copy
import hashlib
from typing import Optional

import pandas as pd
import streamlit as st

from dashboard.services.analysis_service import (
    AnalysisBundle, list_decision_reports, list_stage4_reports, load_saved_analysis,
)
from dashboard.services.data_service import (
    DatasetLoadError, dataset_provenance, load_default_dataset,
)
from dashboard.services.review_service import ReviewStore, default_db_path

BUNDLE = "mx_bundle"
DATASET = "mx_dataset"
PROVENANCE = "mx_provenance"
VALIDATION = "mx_validation"
RUNNING = "mx_running"


def _reports_signature() -> tuple:
    files = list_stage4_reports()[:5] + list_decision_reports()[:10]
    return tuple((p.name, p.stat().st_mtime) for p in files)


@st.cache_resource(show_spinner="Loading saved Stage 4 / Stage 5 reports…")
def _cached_saved_bundle(signature: tuple) -> Optional[AnalysisBundle]:
    try:
        return load_saved_analysis()
    except Exception as exc:  # never break page rendering on a bad file
        return AnalysisBundle(None, None, None, "unavailable", "saved reports",
                              errors=[f"Could not load saved reports: {exc}"])


def get_bundle() -> Optional[AnalysisBundle]:
    if BUNDLE not in st.session_state:
        cached = _cached_saved_bundle(_reports_signature())
        # shallow copy so per-session changes (e.g. re-scoring) never touch the shared cache
        st.session_state[BUNDLE] = copy.copy(cached) if cached else None
    return st.session_state[BUNDLE]


def set_bundle(bundle: Optional[AnalysisBundle]) -> None:
    st.session_state[BUNDLE] = bundle


def get_dataset() -> tuple[Optional[pd.DataFrame], dict]:
    """Active dataset for Dataset Management / next analysis run (default: simulated CSV)."""
    if DATASET not in st.session_state:
        try:
            df = load_default_dataset()
            st.session_state[DATASET] = df
            st.session_state[PROVENANCE] = dataset_provenance(df, "default")
        except DatasetLoadError as exc:
            st.session_state[DATASET] = None
            st.session_state[PROVENANCE] = {"origin": "none", "label": "NO DATASET", "error": str(exc),
                                            "data_source_values": [], "is_simulated": False}
    return st.session_state[DATASET], st.session_state[PROVENANCE]


def set_dataset(df: pd.DataFrame, provenance: dict) -> None:
    st.session_state[DATASET] = df
    st.session_state[PROVENANCE] = provenance
    st.session_state.pop(VALIDATION, None)


def dataset_key(df: Optional[pd.DataFrame]) -> Optional[str]:
    if df is None:
        return None
    return hashlib.sha1(pd.util.hash_pandas_object(df, index=True).values.tobytes()).hexdigest()[:16]


def get_validation(df: Optional[pd.DataFrame]) -> Optional[dict]:
    v = st.session_state.get(VALIDATION)
    return v if v and v.get("key") == dataset_key(df) else None


def set_validation(df: pd.DataFrame, result: dict) -> None:
    st.session_state[VALIDATION] = {**result, "key": dataset_key(df)}


REAL_BUNDLE = "mx_real_bundle"


def _team_signature() -> str:
    try:
        from integration.bharveli_adapter import TARGETS_REL, team_data_dir
        p = team_data_dir() / TARGETS_REL
        return f"{p}:{p.stat().st_mtime}:{p.stat().st_size}"
    except OSError:
        return "missing"


@st.cache_resource(show_spinner="Running the six agents on the real Bharveli targets…")
def _cached_real_bundle(signature: str):
    from dashboard.services.real_service import run_real_analysis
    return run_real_analysis(save=False)


def get_real_bundle():
    """Real Bharveli agent results for this session (first use: live run of the six agents, cached)."""
    if REAL_BUNDLE not in st.session_state:
        st.session_state[REAL_BUNDLE] = copy.copy(_cached_real_bundle(_team_signature()))
    return st.session_state[REAL_BUNDLE]


def set_real_bundle(bundle) -> None:
    st.session_state[REAL_BUNDLE] = bundle


@st.cache_resource
def _store(path: str) -> ReviewStore:
    return ReviewStore(path)


def review_store() -> ReviewStore:
    return _store(str(default_db_path()))
