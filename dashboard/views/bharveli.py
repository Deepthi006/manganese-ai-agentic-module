"""Bharveli Exploration — REAL team targets (read-only). No simulated values are used on this page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components import charts
from dashboard.components.theme import badge
from dashboard.components.widgets import chart, page_header
from dashboard.services.bharveli_service import DATA_LABEL, SCORE_NOTE, TeamDataError, load_context, load_targets

TABLE_COLS = ["rank", "target_id", "priority", "score", "uncertainty", "area_ha", "dist_to_known_working_m",
              "surface_analogue_score", "geologic_setting_score", "centroid_lat", "centroid_lon"]


@st.cache_data(show_spinner=False)
def _load():
    return load_targets(), load_context()


def _exact(v) -> str:
    return "—" if v is None or (isinstance(v, float) and pd.isna(v)) else repr(v) if isinstance(v, float) else str(v)


def _detail_panel(t: pd.Series, drivers: pd.DataFrame, means: dict, key: str) -> None:
    st.markdown(f"{badge(t.target_id, 'real')}{badge('priority: ' + str(t.priority), 'real' if t.priority == 'high' else 'warn')}"
                f"{badge('model confidence: ' + str(t.model_confidence), 'warn')}", unsafe_allow_html=True)
    c = st.columns(3)
    c[0].metric("Prospectivity score", f"{t.score:.4f}", help=SCORE_NOTE)
    c[1].metric("Area", f"{t.area_ha:g} ha")
    c[2].metric("Uncertainty", f"{t.uncertainty:.4f}")
    c = st.columns(3)
    c[0].metric("Distance to known working", f"{t.dist_to_known_working_m:,.1f} m")
    c[1].metric("Surface analogue score", f"{t.surface_analogue_score:.4f}")
    c[2].metric("Geologic setting score", f"{t.geologic_setting_score:.4f}")
    with st.expander("Exact values from the GeoJSON", expanded=False):
        st.dataframe(pd.DataFrame({"field": ["score", "area_ha", "uncertainty", "dist_to_known_working_m",
                                             "surface_analogue_score", "geologic_setting_score", "score_max",
                                             "centroid (lon, lat)"],
                                   "value": [_exact(t.score), _exact(t.area_ha), _exact(t.uncertainty),
                                             _exact(t.dist_to_known_working_m), _exact(t.surface_analogue_score),
                                             _exact(t.geologic_setting_score), _exact(t.score_max),
                                             f"{t.centroid_lon!r}, {t.centroid_lat!r}"]}), hide_index=True)
    a, b = st.columns([3, 2])
    with a:
        chart(charts.shap_bar(drivers, f"{t.target_id} — SHAP feature contributions (team model)"), key=f"{key}_shap")
    with b:
        st.markdown("**Geological / remote-sensing indicators (target means)**")
        if means:
            st.dataframe(pd.DataFrame({"indicator": list(means), "mean value": [round(v, 4) for v in means.values()]}),
                         hide_index=True, height=360)
        else:
            st.caption("No indicator means in the source file.")
    st.caption("Indicators are broadband satellite proxies (Sentinel-1/2, DEM), not mineral identification or assays.")


def render() -> None:
    page_header("Bharveli Exploration", "Bharveli Exploration Targets",
                "Team pipeline output for the MOIL Bharveli / Balaghat study area (Sentinel-1/2 and Copernicus DEM).",
                badges=[(DATA_LABEL, "real"), ("NOT CONFIRMED RESERVES", "bad"), ("HUMAN REVIEW REQUIRED", "warn")])
    try:
        data, ctx = _load()
    except TeamDataError as exc:
        st.error(f"Real Bharveli data could not be loaded: {exc}")
        st.caption("Expected: incoming_team_data/processed/vectors/prospectivity_targets.geojson")
        return
    T, meta = data["targets"], data["meta"]

    st.markdown(
        f'<div class="mx-card"><b>{badge(DATA_LABEL, "real")} Data source.</b> {meta["n_targets"]} targets from '
        f'<code>processed/vectors/prospectivity_targets.geojson</code> (study area {meta["study_area_id"]}, '
        f'model {meta["model_version"]}, data {meta["dataset_version"]}). {SCORE_NOTE} '
        f'Model confidence reported by the team: <b>{meta["model_confidence"]}</b>. '
        f'No simulated grades, tonnage or production values are used on this page.</div>', unsafe_allow_html=True)
    if ctx.get("qc_overall"):
        st.caption(f"Data QC: {ctx['qc_overall']}" + (f" — failing: {', '.join(ctx['qc_failed_checks'])}" if ctx["qc_failed_checks"] else ""))

    top = T.iloc[0]
    c = st.columns(5)
    c[0].metric("Targets", len(T))
    c[1].metric("High priority", int((T.priority == "high").sum()))
    c[2].metric("Top score", f"{top.score:.4f}", help=SCORE_NOTE)
    c[3].metric("Total target area", f"{T.area_ha.sum():,.2f} ha")
    c[4].metric("Median distance to known working", f"{T.dist_to_known_working_m.median():,.0f} m")

    ids = T.target_id.tolist()
    sel = st.selectbox("Select target", ids, index=0, key="bh_target",
                       format_func=lambda i: f"#{int(T.loc[T.target_id == i, 'rank'].iloc[0])} · {i} "
                                             f"(score {T.loc[T.target_id == i, 'score'].iloc[0]:.4f})")
    t = T[T.target_id == sel].iloc[0]

    tab_map, tab_rank, tab_detail, tab_prov = st.tabs(["Map & targets", "Target ranking", "Target details", "Data & provenance"])

    with tab_map:
        chart(charts.target_map(T, data["polygons"], ctx.get("workings"), selected=sel), key="bh_map")
        st.caption("Polygons use the actual GeoJSON coordinates (WGS84). Orange outline = mapped known working "
                   "(OpenStreetMap). Selected target highlighted in orange. Basemap tiles need an internet connection.")
        from dashboard.views.real_pages import explain_box
        explain_box("Bharveli exploration map",
                    "All 15 real exploration-target polygons produced by the team prospectivity model for the "
                    "Bharveli / Balaghat study area (5 km around the MOIL working), on the OpenStreetMap street map (roads, settlements, rivers, land use).",
                    "Fill colour = team priority: teal high, amber medium, grey low. Orange = the target selected "
                    "above. Orange outline = known MOIL Bharveli working.",
                    "Polygons = target outlines from the GeoJSON (MultiPolygon/Polygon, WGS84). Dots = target "
                    "centroids with labels; hover for rank, score, area, uncertainty and distance to the working. "
                    "Exact coordinates are in the table below.",
                    "incoming_team_data/processed/vectors/prospectivity_targets.geojson (read-only, SHA-256 checked); "
                    "known working: incoming_team_data/reference/osm_quarries.json (OpenStreetMap way 101272720).",
                    "OBSERVED: the mapped mine working and the basemap. MODEL PREDICTION: every target polygon and "
                    "score (relative, uncalibrated prospectivity — not a probability of manganese, not a reserve). "
                    "The six agents' analysis of these targets is on Target Ranking and Target Analysis.")
        st.dataframe(T[TABLE_COLS], hide_index=True, column_config={
            "score": st.column_config.NumberColumn("score", format="%.4f"),
            "uncertainty": st.column_config.NumberColumn("uncertainty", format="%.4f"),
            "area_ha": st.column_config.NumberColumn("area (ha)", format="%.2f"),
            "dist_to_known_working_m": st.column_config.NumberColumn("dist. to known working (m)", format="%.0f"),
            "surface_analogue_score": st.column_config.NumberColumn("surface analogue", format="%.4f"),
            "geologic_setting_score": st.column_config.NumberColumn("geologic setting", format="%.4f"),
            "centroid_lat": st.column_config.NumberColumn("centroid lat", format="%.5f"),
            "centroid_lon": st.column_config.NumberColumn("centroid lon", format="%.5f")})

    with tab_rank:
        chart(charts.target_ranking(T, selected=sel, title="Targets ranked by actual prospectivity score"), key="bh_rank")
        spread = T.score.max() - T.score.min()
        st.caption(f"Scores span only {spread:.4f} ({T.score.min():.4f}–{T.score.max():.4f}); error bars show the team "
                   "model's uncertainty, which overlaps between many targets — the ranking is a weak ordering.")
        st.subheader(f"Highest-ranked target: {top.target_id}")
        _detail_panel(top, data["drivers"][top.target_id], data["feature_means"][top.target_id], key="bh_top")

    with tab_detail:
        st.subheader(f"Target {sel} (rank {int(t['rank'])} of {len(T)})")
        _detail_panel(t, data["drivers"][sel], data["feature_means"][sel], key="bh_sel")

    with tab_prov:
        st.markdown("**What this data is — and is not**")
        for line in [
            "Real satellite-derived exploration targets from the team pipeline (Sentinel-2 L2A, Sentinel-1 RTC, "
            "Copernicus DEM GLO-30), study area defined as: " + str(ctx.get("aoi_definition") or "n/a") + ".",
            SCORE_NOTE,
            f"Model confidence (team): {meta['model_confidence']}. Score semantics: {meta['score_semantics']}.",
            "Targets are hypotheses for geological follow-up — not confirmed reserves, not resource estimates, "
            "and not drilling authorisation.",
            "This page does not use the SIMULATED dataset: simulated grades, tonnage and production remain on the "
            "simulated pages and are never combined with Bharveli results.",
        ]:
            st.write(f"- {line}")
        if ctx.get("known_gaps"):
            st.markdown("**Known data gaps (team manifest)**")
            for g in ctx["known_gaps"]:
                st.write(f"- {g}")
        st.markdown("**Source file**")
        st.code(meta["source_file"], language="text")
    st.markdown('<div class="mx-safety"><b>Human geological review is mandatory.</b> These targets are model-ranked '
                'hypotheses from real satellite data; they do not authorise drilling or any field activity.</div>',
                unsafe_allow_html=True)
