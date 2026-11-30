"""
dashboard/services/bharveli_service.py
=======================================
READ-ONLY loader for the REAL Bharveli exploration targets produced by the team
pipeline (incoming_team_data/). Nothing in incoming_team_data/ is modified.

Source: incoming_team_data/processed/vectors/prospectivity_targets.geojson
(15 target polygons, WGS84 lon/lat). Supporting context (all optional, read-only):
qa_reports/d1_qc_report.json, manifests/dataset_manifest.json (known gaps),
reference/osm_quarries.json (mapped known workings).

Semantics (stated by the team pipeline, preserved here): the score is a RELATIVE
prospectivity percentile (0–1), uncalibrated, from positive-unlabelled training.
It is NOT a probability of manganese presence, and targets are NOT reserves.
No simulated values are mixed into these records.
"""

from __future__ import annotations

import json
import os
import pathlib
from typing import Optional

import pandas as pd

from dashboard.services import BASE_DIR

TEAM_DATA_ENV = "MANGANESE_TEAM_DATA"
TARGETS_REL = pathlib.Path("processed/vectors/prospectivity_targets.geojson")
DATA_LABEL = "REAL BHARVELI DATA"
SCORE_NOTE = ("Score = relative prospectivity percentile (0–1) from the team model; uncalibrated. "
              "It is NOT a probability of manganese presence, and targets are NOT confirmed reserves.")


def _rel(path) -> str:
    try:
        return pathlib.Path(path).resolve().relative_to(BASE_DIR.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


class TeamDataError(Exception):
    """Team data missing or not in the expected format."""


def team_data_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get(TEAM_DATA_ENV, BASE_DIR / "incoming_team_data"))


def _read_json(path: pathlib.Path) -> Optional[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _rings(geometry: dict) -> list:
    """Outer and inner rings of a Polygon / MultiPolygon as lists of (lon, lat)."""
    gtype, coords = geometry.get("type"), geometry.get("coordinates") or []
    polys = [coords] if gtype == "Polygon" else coords if gtype == "MultiPolygon" else []
    return [[(float(p[0]), float(p[1])) for p in ring] for poly in polys for ring in poly]


def load_targets(root: Optional[pathlib.Path] = None) -> dict:
    """
    Load the 15 Bharveli targets. Returns {"targets": DataFrame, "polygons": {id: [rings]},
    "drivers": {id: DataFrame}, "feature_means": {id: dict}, "meta": {...}}.
    Raises TeamDataError if the file is missing or malformed.
    """
    root = pathlib.Path(root) if root else team_data_dir()
    path = root / TARGETS_REL
    gj = _read_json(path)
    if gj is None:
        raise TeamDataError(f"Bharveli targets file not found or unreadable: {path}")
    if gj.get("type") != "FeatureCollection" or not gj.get("features"):
        raise TeamDataError(f"{path.name} is not a non-empty GeoJSON FeatureCollection.")

    rows, polygons, drivers, means = [], {}, {}, {}
    for feat in gj["features"]:
        p = feat.get("properties") or {}
        tid = p.get("target_id")
        if not tid or "score" not in p:
            raise TeamDataError("A feature is missing target_id or score.")
        cen = p.get("centroid") or [None, None]
        rows.append({
            "target_id": tid,
            "centroid_lon": cen[0], "centroid_lat": cen[1],
            "area_ha": p.get("area_ha"),
            "score": p.get("score"), "score_max": p.get("score_max"),
            "uncertainty": p.get("uncertainty"),
            "dist_to_known_working_m": p.get("dist_to_known_working_m"),
            "surface_analogue_score": p.get("surface_analogue_score"),
            "geologic_setting_score": p.get("geologic_setting_score"),
            "priority": p.get("priority"),
            "model_confidence": p.get("model_confidence"),
            "model_version": p.get("model_version"), "dataset_version": p.get("dataset_version"),
            "study_area_id": p.get("study_area_id"), "score_semantics": p.get("score_semantics"),
            "geometry_type": (feat.get("geometry") or {}).get("type"),
            "n_evidence_ids": len(p.get("evidence_ids") or []),
        })
        polygons[tid] = _rings(feat.get("geometry") or {})
        drv = [{**d, "direction": "positive"} for d in (p.get("top_positive_drivers") or [])] + \
              [{**d, "direction": "negative"} for d in (p.get("top_negative_drivers") or [])]
        drivers[tid] = pd.DataFrame(drv, columns=["feature", "shap", "modality", "direction"])
        means[tid] = p.get("feature_means") or {}

    df = pd.DataFrame(rows)
    df = df.sort_values(["score", "target_id"], ascending=[False, True]).reset_index(drop=True)
    df.insert(0, "rank", range(1, len(df) + 1))
    first = rows[0]
    return {
        "targets": df, "polygons": polygons, "drivers": drivers, "feature_means": means,
        "meta": {"source_file": _rel(path), "n_targets": len(df), "model_version": first["model_version"],
                 "dataset_version": first["dataset_version"], "study_area_id": first["study_area_id"],
                 "score_semantics": first["score_semantics"], "model_confidence": first["model_confidence"]},
    }


def load_context(root: Optional[pathlib.Path] = None) -> dict:
    """Optional real context: QC result, known data gaps and mapped known workings (outlines)."""
    root = pathlib.Path(root) if root else team_data_dir()
    qc = _read_json(root / "qa_reports" / "d1_qc_report.json") or {}
    manifest = _read_json(root / "manifests" / "dataset_manifest.json") or {}
    osm = _read_json(root / "reference" / "osm_quarries.json") or {}
    workings = []
    for el in osm.get("elements", []):
        geom = el.get("geometry") or []
        if geom:
            workings.append({"id": el.get("id"), "name": (el.get("tags") or {}).get("name") or f"OSM way {el.get('id')}",
                             "ring": [(float(g["lon"]), float(g["lat"])) for g in geom]})
    failed = [k for k, v in (qc.get("checks") or {}).items() if v.get("status") == "FAIL"]
    return {"qc_overall": qc.get("overall"), "qc_failed_checks": failed,
            "known_gaps": manifest.get("known_gaps", []), "aoi_definition": manifest.get("aoi_definition"),
            "workings": workings}
