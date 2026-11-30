"""
integration/bharveli_adapter.py
================================
READ-ONLY adapter: real Bharveli prospectivity targets  ->  validated, provenance-tracked
agent inputs for the REAL_BHARVELI mode of the six agents.

Source (never modified):
    incoming_team_data/processed/vectors/prospectivity_targets.geojson
Optional context (never modified):
    manifests/dataset_manifest.json   study-area extent, CRS, known data gaps
    qa_reports/d1_qc_report.json      team QC checks
    reference/osm_quarries.json       mapped known workings (OSM)
    reference/production_panel.csv    official production / trade statistics (IBM, MOIL)
    reference/resource_reference.json official declared reserves of the existing MOIL mine

Validation performed per target
-------------------------------
  ERROR   (target excluded):  missing target_id / score / geometry, duplicate target_id,
                              invalid geometry (type, ring closure, < 4 points, non-finite
                              or out-of-range coordinates), score outside [0, 1]
  WARNING (target kept):      optional field missing, sub-score / uncertainty outside [0, 1],
                              area_ha <= 0, negative distance, score > score_max,
                              coordinates or centroid outside the manifest study-area bbox,
                              polygon area disagrees with area_ha by > 25 %,
                              no SHAP drivers

Semantics are preserved from the source: the score is a RELATIVE, UNCALIBRATED prospectivity
percentile from positive-unlabelled training. It is not a probability of manganese, and no
grade, tonnage or reserve exists in this data.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import pathlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import pandas as pd

from agents.modes import REAL_BHARVELI

ADAPTER_VERSION = "1.0.0"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
TEAM_DATA_ENV = "MANGANESE_TEAM_DATA"
TARGETS_REL = pathlib.Path("processed/vectors/prospectivity_targets.geojson")

REQUIRED_FIELDS = ("target_id", "score")
UNIT_FIELDS = ("score", "score_max", "uncertainty", "surface_analogue_score", "geologic_setting_score")
OPTIONAL_FIELDS = ("centroid", "area_ha", "score_max", "uncertainty", "dist_to_known_working_m",
                   "surface_analogue_score", "geologic_setting_score", "priority", "model_confidence",
                   "top_positive_drivers", "top_negative_drivers", "feature_means")
# Evidence that the exploration decision would need but that is NOT in the real data.
UNAVAILABLE_EVIDENCE = {
    "manganese_grade_pct": "No assays or geochemistry in the team data.",
    "estimated_tonnage_Mt": "No drillholes, survey or density data — tonnage cannot be estimated.",
    "resource_category": "JORC/UNFC classification requires drilling and assay data.",
    "depth_to_ore_m": "No drillholes or subsurface geophysics.",
    "magnetic_intensity_nT": "No magnetic survey (Sentinel-1 SAR is radar, not magnetics).",
    "iron_content_pct": "No assays.",
    "target_level_production_or_demand": "Targets are undeveloped; no production exists at target level.",
    "geology_vectors": "GSI 1:50k lithology/fault vectors not available (team QC check FAIL).",
}
AREA_TOLERANCE = 0.25


def project_relative(path) -> str:
    """Portable path for reports: POSIX path relative to the project root when inside it, else as given."""
    p = pathlib.Path(path)
    try:
        return p.resolve().relative_to(BASE_DIR.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


class AdapterError(Exception):
    """Source missing, unreadable or not a usable GeoJSON FeatureCollection."""


@dataclass
class BharveliDataset:
    targets: list                      # validated target dicts (ERROR targets excluded)
    polygons: dict                     # target_id -> list of rings [(lon, lat), ...]
    issues: list                       # [{severity, target_id, field, message}]
    excluded: list                     # target_ids excluded by ERROR issues
    provenance: dict
    context: dict = field(default_factory=dict)

    @property
    def frame(self) -> pd.DataFrame:
        cols = ["target_id", "centroid_lon", "centroid_lat", "area_ha", "score", "score_max", "uncertainty",
                "dist_to_known_working_m", "surface_analogue_score", "geologic_setting_score", "priority",
                "model_confidence", "n_missing_fields"]
        return pd.DataFrame([{c: t.get(c) for c in cols} for t in self.targets], columns=cols)

    def issue_counts(self) -> dict:
        out = {"ERROR": 0, "WARNING": 0}
        for i in self.issues:
            out[i["severity"]] = out.get(i["severity"], 0) + 1
        return out

    def to_agent_inputs(self, run_id: str) -> dict:
        """Structured input contract for the REAL_BHARVELI mode of all six agents."""
        return {
            "data_mode": REAL_BHARVELI,
            "run_id": run_id,
            "source": "real_bharveli_team_geojson",
            "real_targets": [dict(t) for t in self.targets],
            "adapter_issues": list(self.issues),
            "adapter_excluded": list(self.excluded),
            "provenance": dict(self.provenance),
            "real_context": dict(self.context),
            "unavailable_evidence": dict(UNAVAILABLE_EVIDENCE),
        }


def team_data_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get(TEAM_DATA_ENV, BASE_DIR / "incoming_team_data"))


def _sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_json(path: pathlib.Path) -> Optional[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _num(v) -> Optional[float]:
    """Float or None (rejects bools, strings, NaN, inf)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


def _ring_area_ha(ring: list) -> float:
    """Planar polygon area (ha) of a lon/lat ring via a local equirectangular projection."""
    if len(ring) < 4:
        return 0.0
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    mx, my = 111_320.0 * math.cos(lat0), 110_574.0
    pts = [(p[0] * mx, p[1] * my) for p in ring]
    a = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:]))
    return abs(a) / 2 / 10_000


def _parse_geometry(geom: dict) -> tuple[list, list, float]:
    """Return (rings, problems, area_ha). Area = outer rings minus holes."""
    problems, rings, area = [], [], 0.0
    if not isinstance(geom, dict):
        return [], ["geometry missing"], 0.0
    gtype, coords = geom.get("type"), geom.get("coordinates")
    if gtype not in ("Polygon", "MultiPolygon") or not isinstance(coords, list) or not coords:
        return [], [f"unsupported or empty geometry type {gtype!r}"], 0.0
    polys = [coords] if gtype == "Polygon" else coords
    for poly in polys:
        for k, ring in enumerate(poly or []):
            try:
                pts = [(float(p[0]), float(p[1])) for p in ring]
            except (TypeError, ValueError, IndexError):
                problems.append("non-numeric coordinate")
                continue
            if any(not (math.isfinite(x) and math.isfinite(y)) for x, y in pts):
                problems.append("non-finite coordinate")
                continue
            if any(not (-180 <= x <= 180 and -90 <= y <= 90) for x, y in pts):
                problems.append("coordinate outside WGS84 range")
                continue
            if len(pts) < 4:
                problems.append(f"ring with {len(pts)} points (< 4)")
                continue
            if pts[0] != pts[-1]:
                problems.append("ring not closed")
                continue
            rings.append(pts)
            area += _ring_area_ha(pts) * (1 if k == 0 else -1)
    if not rings and not problems:
        problems.append("no rings")
    return rings, problems, area


def _load_context(root: pathlib.Path) -> dict:
    manifest = _read_json(root / "manifests" / "dataset_manifest.json") or {}
    qc = _read_json(root / "qa_reports" / "d1_qc_report.json") or {}
    osm = _read_json(root / "reference" / "osm_quarries.json") or {}
    resource_ref = _read_json(root / "reference" / "resource_reference.json")
    panel = []
    p = root / "reference" / "production_panel.csv"
    if p.exists():
        with open(p, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                try:
                    r["value_tonnes"] = float(r["value_tonnes"])
                except (KeyError, ValueError):
                    continue
                panel.append(r)
    workings = []
    for el in osm.get("elements", []):
        geom = el.get("geometry") or []
        if geom:
            workings.append({"id": el.get("id"), "name": (el.get("tags") or {}).get("name") or f"OSM way {el.get('id')}",
                             "ring": [(float(g["lon"]), float(g["lat"])) for g in geom]})
    checks = qc.get("checks") or {}
    return {
        "study_area_bbox_wgs84": (manifest.get("spatial_extent") or {}).get("wgs84_bounds"),
        "crs_native": manifest.get("crs"), "crs_interchange": manifest.get("geometry_interchange_crs"),
        "aoi_definition": manifest.get("aoi_definition"), "known_gaps": manifest.get("known_gaps", []),
        "manifest_sources": manifest.get("sources"),
        "team_qc_overall": qc.get("overall"),
        "team_qc_checks": {k: v.get("status") for k, v in checks.items()},
        "team_qc_failed": {k: v.get("detail") for k, v in checks.items() if v.get("status") == "FAIL"},
        "known_workings": workings,
        "production_panel": panel,
        "resource_reference": resource_ref,
    }


def load_bharveli(root: Optional[pathlib.Path] = None) -> BharveliDataset:
    """Load and validate the real Bharveli targets. Raises AdapterError if unusable."""
    root = pathlib.Path(root) if root else team_data_dir()
    path = root / TARGETS_REL
    if not path.is_file():
        raise AdapterError(f"Bharveli targets file not found: {path}")
    gj = _read_json(path)
    if gj is None:
        raise AdapterError(f"{path.name} is not valid JSON.")
    if gj.get("type") != "FeatureCollection" or not isinstance(gj.get("features"), list) or not gj["features"]:
        raise AdapterError(f"{path.name} is not a non-empty GeoJSON FeatureCollection.")

    ctx = _load_context(root)
    bbox = ctx.get("study_area_bbox_wgs84")
    issues, targets, polygons, excluded, seen = [], [], {}, [], set()

    def issue(sev, tid, fld, msg):
        issues.append({"severity": sev, "target_id": tid, "field": fld, "message": msg})

    for idx, feat in enumerate(gj["features"]):
        p = (feat or {}).get("properties") or {}
        tid = p.get("target_id")
        label = tid if isinstance(tid, str) and tid else f"feature[{idx}]"
        errors_before = sum(1 for i in issues if i["severity"] == "ERROR")

        if not isinstance(tid, str) or not tid.strip():
            issue("ERROR", label, "target_id", "missing target_id")
        elif tid in seen:
            issue("ERROR", label, "target_id", "duplicate target_id — only the first occurrence is kept")
        score = _num(p.get("score"))
        if score is None:
            issue("ERROR", label, "score", "missing or non-numeric score")
        elif not 0 <= score <= 1:
            issue("ERROR", label, "score", f"score {score} outside [0, 1]")
        rings, gprob, geom_area = _parse_geometry(feat.get("geometry"))
        for g in gprob:
            issue("ERROR" if not rings else "WARNING", label, "geometry", g)
        if not rings:
            issue("ERROR", label, "geometry", "no valid polygon ring")

        if sum(1 for i in issues if i["severity"] == "ERROR") > errors_before:
            excluded.append(label)
            continue
        seen.add(tid)

        rec = {"target_id": tid, "source_feature_index": idx, "data_mode": REAL_BHARVELI}
        missing = [f for f in OPTIONAL_FIELDS if p.get(f) in (None, [], {})]
        for f in missing:
            issue("WARNING", tid, f, "field missing in source")
        for f in ("score", "score_max", "uncertainty", "area_ha", "dist_to_known_working_m",
                  "surface_analogue_score", "geologic_setting_score"):
            rec[f] = _num(p.get(f))
            if p.get(f) is not None and rec[f] is None:
                issue("WARNING", tid, f, "non-numeric value treated as missing")
        for f in UNIT_FIELDS:
            if rec.get(f) is not None and not 0 <= rec[f] <= 1:
                issue("WARNING", tid, f, f"{rec[f]} outside [0, 1]")
        if rec["area_ha"] is not None and rec["area_ha"] <= 0:
            issue("WARNING", tid, "area_ha", "area_ha <= 0")
        if rec["dist_to_known_working_m"] is not None and rec["dist_to_known_working_m"] < 0:
            issue("WARNING", tid, "dist_to_known_working_m", "negative distance")
        if rec["score_max"] is not None and rec["score_max"] < rec["score"]:
            issue("WARNING", tid, "score_max", "score_max < score (inconsistent)")

        cen = p.get("centroid")
        clon, clat = (_num(cen[0]), _num(cen[1])) if isinstance(cen, list) and len(cen) == 2 else (None, None)
        if clon is None:   # fall back to the mean of the outer-ring vertices
            pts = [pt for r in rings for pt in r[:-1]]
            clon, clat = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
            issue("WARNING", tid, "centroid", "centroid missing — computed from polygon vertices")
        rec["centroid_lon"], rec["centroid_lat"] = clon, clat
        if bbox:
            pad = 0.01
            inside = lambda x, y: bbox[0] - pad <= x <= bbox[2] + pad and bbox[1] - pad <= y <= bbox[3] + pad
            if not inside(clon, clat):
                issue("WARNING", tid, "centroid", "centroid outside the manifest study-area bbox")
            if not all(inside(x, y) for r in rings for x, y in r):
                issue("WARNING", tid, "geometry", "polygon extends outside the manifest study-area bbox")
        rec["geometry_area_ha"] = round(geom_area, 4)
        if rec["area_ha"] and rec["area_ha"] > 0:
            rel = abs(geom_area - rec["area_ha"]) / rec["area_ha"]
            rec["area_consistency_rel_diff"] = round(rel, 4)
            if rel > AREA_TOLERANCE:
                issue("WARNING", tid, "area_ha",
                      f"polygon area {geom_area:.2f} ha differs from area_ha {rec['area_ha']} by {rel:.0%}")

        drivers = []
        for direction, key in (("positive", "top_positive_drivers"), ("negative", "top_negative_drivers")):
            for d in p.get(key) or []:
                v = _num((d or {}).get("shap"))
                if v is None or not d.get("feature"):
                    issue("WARNING", tid, key, "malformed SHAP driver skipped")
                    continue
                drivers.append({"feature": str(d["feature"]), "shap": v,
                                "modality": str(d.get("modality") or "unknown"), "direction": direction})
        if not drivers:
            issue("WARNING", tid, "shap", "no SHAP feature contributions available")
        rec["shap_drivers"] = drivers
        rec["feature_means"] = {k: _num(v) for k, v in (p.get("feature_means") or {}).items()}
        for f in ("priority", "model_confidence", "model_version", "dataset_version", "study_area_id", "score_semantics"):
            rec[f] = p.get(f)
        rec["missing_fields"] = missing
        rec["n_missing_fields"] = len(missing)
        rec["source_reference"] = {"file": str(TARGETS_REL).replace("\\", "/"), "feature_index": idx,
                                   "evidence_ids": p.get("evidence_ids") or []}
        targets.append(rec)
        polygons[tid] = rings

    if not targets:
        raise AdapterError("No valid targets after validation: " +
                           "; ".join(f"{i['target_id']}: {i['message']}" for i in issues if i["severity"] == "ERROR"))

    first = targets[0]
    stat = path.stat()
    provenance = {
        "data_mode": REAL_BHARVELI,
        "source_file": project_relative(path),
        "source_file_relative": "incoming_team_data/" + str(TARGETS_REL).replace("\\", "/"),
        "source_sha256": _sha256(path),
        "source_size_bytes": stat.st_size,
        "source_modified_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        "n_features_in_source": len(gj["features"]),
        "n_targets_valid": len(targets),
        "n_targets_excluded": len(excluded),
        "study_area_id": first.get("study_area_id"),
        "model_version": first.get("model_version"),
        "dataset_version": first.get("dataset_version"),
        "score_semantics": first.get("score_semantics"),
        "model_confidence": first.get("model_confidence"),
        "crs": ctx.get("crs_interchange") or "EPSG:4326",
        "adapter": "integration/bharveli_adapter.py", "adapter_version": ADAPTER_VERSION,
        "loaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "read_only": True,
        "upstream_sources": "Sentinel-2 L2A, Sentinel-1 RTC, Copernicus DEM GLO-30 (team pipeline)",
    }
    return BharveliDataset(targets, polygons, issues, excluded, provenance, ctx)
