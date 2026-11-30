"""
tests/test_stage6_bharveli.py
==============================
Bharveli Exploration page (REAL team data, read-only) and the Agentic AI workflow view.
Skipped automatically if incoming_team_data/ is not present.
"""

import hashlib
import json
import pathlib
import sys

import pandas as pd
import plotly.graph_objects as go
import pytest

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from dashboard.components import charts
from dashboard.services import bharveli_service as bs

GEOJSON = BASE_DIR / "incoming_team_data" / bs.TARGETS_REL
pytestmark = pytest.mark.skipif(not GEOJSON.exists(), reason="incoming_team_data not present")


@pytest.fixture(scope="module")
def data():
    return bs.load_targets()


@pytest.fixture(autouse=True)
def isolated_review_db(tmp_path, monkeypatch):
    monkeypatch.setenv("MANGANESE_REVIEW_DB", str(tmp_path / "reviews.db"))


def _app(module):
    from streamlit.testing.v1 import AppTest
    return AppTest.from_string(f"import sys\nsys.path.insert(0, r'{BASE_DIR}')\nfrom dashboard.views import {module}\n"
                               f"{module}.render()\n", default_timeout=180)


class TestBharveliService:
    def test_fifteen_targets_loaded(self, data):
        assert len(data["targets"]) == 15 and data["meta"]["n_targets"] == 15
        assert sorted(data["targets"].target_id) == [f"TGT_{i:03d}" for i in range(1, 16)]

    def test_tgt001_exact_values(self, data):
        t = data["targets"].set_index("target_id").loc["TGT_001"]
        assert t.score == 0.942034900188446
        assert t.area_ha == 7
        assert t.uncertainty == 0.03626915067434311
        assert t.dist_to_known_working_m == 250.59928172283335
        assert t.surface_analogue_score == 0.9499775368274084
        assert t.geologic_setting_score == 0.9340923514037694

    def test_ranked_by_actual_score(self, data):
        T = data["targets"]
        assert T["rank"].tolist() == list(range(1, 16))
        assert T.score.is_monotonic_decreasing and T.iloc[0].target_id == "TGT_001"

    def test_values_match_source_geojson(self, data):
        raw = {f["properties"]["target_id"]: f["properties"] for f in json.loads(GEOJSON.read_text(encoding="utf-8"))["features"]}
        for _, t in data["targets"].iterrows():
            for col in ["score", "area_ha", "uncertainty", "dist_to_known_working_m", "priority"]:
                assert t[col] == raw[t.target_id][col]

    def test_polygons_use_real_bharveli_coordinates(self, data):
        for tid, rings in data["polygons"].items():
            assert rings, tid
            for ring in rings:
                assert all(80.1 < lon < 80.35 and 21.75 < lat < 21.95 for lon, lat in ring), tid

    def test_shap_drivers_present(self, data):
        d = data["drivers"]["TGT_001"]
        assert set(d.direction) == {"positive", "negative"} and pd.api.types.is_numeric_dtype(d.shap)
        assert d.loc[d.feature == "lineament_density", "shap"].iloc[0] == 1.9157

    def test_team_data_not_modified(self):
        before = hashlib.sha256(GEOJSON.read_bytes()).hexdigest()
        bs.load_targets(); bs.load_context()
        assert hashlib.sha256(GEOJSON.read_bytes()).hexdigest() == before

    def test_missing_and_malformed_files(self, tmp_path):
        with pytest.raises(bs.TeamDataError):
            bs.load_targets(tmp_path)
        p = tmp_path / bs.TARGETS_REL
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
        with pytest.raises(bs.TeamDataError):
            bs.load_targets(tmp_path)

    def test_context(self):
        ctx = bs.load_context()
        assert ctx["qc_overall"] == "PASS_WITH_GAPS" and "geology_vectors_present" in ctx["qc_failed_checks"]
        assert any("Bharveli" in w["name"] for w in ctx["workings"])

    def test_score_is_labelled_not_probability(self):
        assert "NOT a probability" in bs.SCORE_NOTE and "NOT confirmed reserves" in bs.SCORE_NOTE


class TestBharveliCharts:
    def test_target_map(self, data):
        fig = charts.target_map(data["targets"], data["polygons"], bs.load_context()["workings"], selected="TGT_001")
        assert all(isinstance(t, go.Scattermap) for t in fig.data)
        assert len(fig.data[-1].lat) == 15

    def test_map_basemap_osm_no_key_frame_safe(self, data):
        """Regression: basemap = Plotly's built-in OpenStreetMap style (no API key; CARTO raster tiles now return
        'API KEY REQUIRED'), whose credit link opens in a new tab (Streamlit Cloud runs apps in a frame and
        www.openstreetmap.org refuses to load inside frames)."""
        import pathlib
        import streamlit
        fig = charts.target_map(data["targets"], data["polygons"], bs.load_context()["workings"], selected="TGT_001")
        m = fig.layout.map
        assert m.style == "open-street-map" and not m.layers
        assert "cartocdn" not in fig.to_json() and "carto-darkmatter" not in fig.to_json()
        assert fig.data[-1].textfont.color == charts.TARGET_LABEL_COLOR        # dark labels on the light map
        # the plotly.js bundled in Streamlit's frontend defines this style with a new-tab credit link
        bundle = next((p for p in (pathlib.Path(streamlit.__file__).parent / "static").rglob("*.js")
                       if "plotly-osm-tiles" in p.read_text(encoding="utf-8", errors="ignore")), None)
        if bundle is None:
            pytest.skip("Streamlit frontend bundle with plotly.js not found")
        js = bundle.read_text(encoding="utf-8", errors="ignore")
        assert 'target="_blank" href="https://www.openstreetmap.org/copyright"' in js
        # targets unchanged: 15 polygons + centroid layer with all 15 labels at the real coordinates
        cen = fig.data[-1]
        assert list(cen.text) == data["targets"].target_id.tolist()
        assert list(cen.lat) == data["targets"].centroid_lat.tolist() and list(cen.lon) == data["targets"].centroid_lon.tolist()
        assert sum(1 for t in fig.data if t.fill == "toself" and t.name.startswith("TGT_")) == 15

    def test_ranking_chart(self, data):
        fig = charts.target_ranking(data["targets"])
        assert len(fig.data[0].x) == 15 and list(fig.data[0].y)[-1] == "TGT_001"

    def test_shap_chart_colours(self, data):
        fig = charts.shap_bar(data["drivers"]["TGT_001"])
        cols = dict(zip(fig.data[0].x, fig.data[0].marker.color))
        assert all((c == charts.PALETTE["teal"]) == (v > 0) for v, c in cols.items())

    def test_empty_inputs(self):
        assert not charts.target_map(pd.DataFrame(), {}).data and not charts.shap_bar(pd.DataFrame()).data


class TestPages:
    def test_bharveli_page_renders_real_data(self):
        at = _app("bharveli").run()
        assert not at.exception, [e.value for e in at.exception]
        badges = " ".join(m.value for m in at.markdown)
        assert "REAL BHARVELI DATA" in badges and "NOT CONFIRMED RESERVES" in badges
        m = {x.label: x.value for x in at.metric}
        assert m["Targets"] == "15" and m["Top score"] == "0.9420"
        assert m["Prospectivity score"] == "0.9420" and m["Area"] == "7 ha" and m["Uncertainty"] == "0.0363"
        assert m["Distance to known working"] == "250.6 m"
        assert m["Surface analogue score"] == "0.9500" and m["Geologic setting score"] == "0.9341"

    def test_bharveli_page_has_no_simulated_values(self):
        at = _app("bharveli").run()
        labels = {x.label for x in at.metric}
        assert not labels & {"Average Mn grade", "Total estimated tonnage", "Total production", "Contained Mn (filtered)"}
        assert any("No simulated grades, tonnage or production" in m.value for m in at.markdown)

    def test_target_selection(self):
        at = _app("bharveli").run()
        at.selectbox(key="bh_target").set_value("TGT_004").run()
        assert not at.exception
        assert any("Target TGT_004" in s.value for s in at.subheader)

    def test_agentic_workflow_rendered(self):
        at = _app("control_centre").run()
        assert not at.exception, [e.value for e in at.exception]
        flow = " ".join(m.value for m in at.markdown if "mx-flow" in m.value)
        for part in ["Data Validation", "Geological Analysis", "Resource Assessment", "Production Risk",
                     "Exploration Decision", "Recommendation", "Decision Engine (Stage 5)", "Human Review"]:
            assert part in flow, part
        assert "SIMULATED DATA" in " ".join(m.value for m in at.markdown)
