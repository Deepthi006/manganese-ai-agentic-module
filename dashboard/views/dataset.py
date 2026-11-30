"""2. Dataset Management."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components import charts
from dashboard.components.widgets import badges, chart, link_to, page_header
from dashboard.services.data_service import (
    DatasetLoadError, dataset_provenance, load_dataset_metadata, load_default_dataset,
    parse_uploaded_file, processed_dataset, profile_dataset, to_csv_bytes, validate_dataset,
)
from dashboard.state import get_bundle, get_dataset, get_validation, set_dataset, set_validation


def _provenance_badges(prov: dict) -> list:
    items = [(prov["label"], "info" if prov.get("is_simulated") else "warn")]
    if prov.get("is_simulated"):
        items.append(("NOT REAL FIELD DATA", "bad"))
    return items


def render() -> None:
    page_header("Data", "Dataset Management",
                "Load the default simulated dataset or upload CSV / JSON, then validate it with the existing "
                "Data Validation Agent.")

    df, prov = get_dataset()
    with st.container(border=True):
        left, right = st.columns([2, 3])
        with left:
            st.markdown("**Data source**")
            if st.button("Load default simulated dataset", icon=":material/restart_alt:"):
                try:
                    new = load_default_dataset()
                    set_dataset(new, dataset_provenance(new, "default"))
                    st.rerun()
                except DatasetLoadError as exc:
                    st.error(str(exc))
        with right:
            up = st.file_uploader("Upload CSV or JSON", type=["csv", "json"], key="ds_upload")
            if up is not None and st.session_state.get("ds_loaded_name") != (up.name, up.size):
                try:
                    new = parse_uploaded_file(up.name, up.getvalue())
                    set_dataset(new, dataset_provenance(new, up.name))
                    st.session_state["ds_loaded_name"] = (up.name, up.size)
                    st.success(f"Loaded {up.name}: {len(new):,} rows × {len(new.columns)} columns.")
                    df, prov = get_dataset()
                except DatasetLoadError as exc:
                    st.error(f"Upload rejected — {exc}")

    if df is None:
        st.error(prov.get("error", "No dataset available."))
        return

    badges(_provenance_badges(prov))
    if prov.get("is_simulated"):
        meta = load_dataset_metadata()
        st.caption(meta.get("disclaimer", "All records are SIMULATED for academic demonstration."))

    profile = profile_dataset(df)
    c = st.columns(5)
    c[0].metric("Rows", f"{profile['rows']:,}")
    c[1].metric("Columns", profile["columns"])
    c[2].metric("Missing cells", f"{profile['total_missing']:,}")
    c[3].metric("Duplicate rows", profile["duplicate_rows"])
    c[4].metric("Duplicate location IDs", profile["duplicate_location_ids"] if profile["duplicate_location_ids"] is not None else "n/a")
    if profile["missing_required_columns"]:
        st.warning(f"Missing columns required by the Data Validation Agent: {profile['missing_required_columns']}")

    tab_prev, tab_schema, tab_quality, tab_valid, tab_dl = st.tabs(
        ["Preview", "Columns & types", "Missing & duplicates", "Validation", "Download"])

    with tab_prev:
        n = st.slider("Rows to preview", 5, min(500, len(df)), min(25, len(df)), key="ds_prev_n") \
            if len(df) > 5 else len(df)
        st.dataframe(df.head(n), hide_index=True)

    with tab_schema:
        st.dataframe(profile["dtypes"], hide_index=True)

    with tab_quality:
        miss = profile["dtypes"][profile["dtypes"]["missing"] > 0]
        if miss.empty:
            st.success("No missing values detected.")
        else:
            chart(charts.bar(miss, "column", "missing", title="Missing values per column", text="missing"), key="ds_missing")
        if profile["duplicate_rows"]:
            st.warning(f"{profile['duplicate_rows']} duplicate rows (showing up to 20):")
            st.dataframe(profile["duplicate_row_preview"], hide_index=True)
        else:
            st.success("No duplicate rows detected.")

    with tab_valid:
        st.caption("Runs the existing **Data Validation Agent** (Stage 3) — schema, types, ranges, categories, "
                   "logic rules, quality score. It is the same critical agent used by the orchestrator.")
        if st.button("Validate dataset", type="primary", icon=":material/fact_check:"):
            set_validation(df, validate_dataset(df))
        res = get_validation(df)
        if res:
            out = res["outputs"]
            if res["is_valid"]:
                st.success(f"Validation PASSED — quality score {out.get('quality_score')} %.")
            else:
                st.error("Validation FAILED — the orchestrator would halt on this dataset.")
            for e in res["errors"]:
                st.code(e.splitlines()[0] if e else e)
            if out:
                c = st.columns(3)
                c[0].metric("Quality score", f"{out.get('quality_score')} %")
                c[1].metric("Warnings", len(out.get("validation_warnings", [])))
                c[2].metric("Logic violations", len(out.get("logic_violations", [])))
                for w in out.get("validation_warnings", []) + out.get("logic_violations", []):
                    st.write(f"- {w}")
                if out.get("range_violations"):
                    st.dataframe(pd.DataFrame(out["range_violations"]).T)
                if out.get("category_violations"):
                    st.json(out["category_violations"], expanded=False)
            if res["is_valid"]:
                link_to("control", "Analyse this dataset in the Control Centre")
        else:
            st.info("Not validated yet in this session.")

    with tab_dl:
        bundle = get_bundle()
        dr = bundle.decision_report if bundle else None
        same = bool(dr) and "location_id" in df.columns and \
            set(df["location_id"].astype(str)) == {t["location_id"] for t in dr["ranked_targets"]}
        include = st.checkbox("Include Stage 5 scores (when the analysed locations match)", value=same, disabled=not same)
        out_df = processed_dataset(df, dr if (include and same) else None)
        st.caption(f"Processed dataset: numeric columns coerced, text trimmed"
                   f"{', Stage 5 scores joined' if include and same else ''}. {len(out_df):,} rows × {len(out_df.columns)} columns.")
        st.download_button("Download processed CSV", to_csv_bytes(out_df), "manganese_processed_dataset.csv",
                           "text/csv", icon=":material/download:")
