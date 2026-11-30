"""
dashboard/components/charts.py
===============================
Plotly figure builders. Pure functions (no Streamlit) so they are unit-testable.
They only visualise values already computed by the agents / Decision Engine.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from dashboard.components.theme import (
    CATEGORY_COLORS, PALETTE, REVIEW_COLORS, RISK_COLORS, SEQUENCE, TIER_COLORS,
)

FONT = dict(family="Inter, Segoe UI, sans-serif", color=PALETTE["text"], size=12)


def style(fig: go.Figure, title: Optional[str] = None, height: int = 380) -> go.Figure:
    fig.update_layout(
        template="plotly_dark",
        title=dict(text=title, x=0.01, font=dict(size=15)) if title else None,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=FONT, height=height, colorway=SEQUENCE,
        margin=dict(l=10, r=10, t=50 if title else 20, b=10),
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", y=-0.18),
        hoverlabel=dict(bgcolor=PALETTE["panel_2"], font_color=PALETTE["text"]),
    )
    fig.update_xaxes(gridcolor=PALETTE["border"], zerolinecolor=PALETTE["border"])
    fig.update_yaxes(gridcolor=PALETTE["border"], zerolinecolor=PALETTE["border"])
    return fig


def empty_figure(message: str = "No data available") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, font=dict(color=PALETTE["muted"], size=14))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return style(fig, height=260)


def _need(df: pd.DataFrame, cols) -> bool:
    return df is not None and not df.empty and all(c in df.columns for c in cols)


def _color_map(col: Optional[str]) -> Optional[dict]:
    return {"risk_level": RISK_COLORS, "final_tier": TIER_COLORS, "score_tier": TIER_COLORS,
            "resource_category": CATEGORY_COLORS, "review_status": REVIEW_COLORS}.get(col or "")


# ---------------------------------------------------------------------------
def location_map(df: pd.DataFrame, color: str = "geological_zone", size: Optional[str] = None,
                 hover: Optional[list] = None, title: str = "Exploration locations") -> go.Figure:
    """Geographic scatter (offline-safe scatter_geo, no tile server needed)."""
    if not _need(df, ["latitude", "longitude"]):
        return empty_figure("Latitude / longitude not available")
    plot_df = df.copy()
    if size and size in plot_df.columns:
        plot_df[size] = pd.to_numeric(plot_df[size], errors="coerce").clip(lower=0).fillna(0)
    fig = px.scatter_geo(
        plot_df, lat="latitude", lon="longitude",
        color=color if color in plot_df.columns else None,
        size=size if size in plot_df.columns else None, size_max=16,
        hover_name="location_id" if "location_id" in plot_df.columns else None,
        hover_data=[h for h in (hover or []) if h in plot_df.columns],
        color_discrete_map=_color_map(color), color_discrete_sequence=SEQUENCE,
    )
    fig.update_geos(
        fitbounds="locations", showcountries=True, countrycolor=PALETTE["slate"],
        showland=True, landcolor=PALETTE["panel_2"], showocean=True, oceancolor=PALETTE["bg"],
        showlakes=False, bgcolor="rgba(0,0,0,0)", showframe=False, resolution=50,
    )
    fig.update_traces(marker=dict(line=dict(width=0.4, color=PALETTE["bg"]), opacity=0.85))
    return style(fig, title, height=480)


def histogram(df: pd.DataFrame, x: str, color: Optional[str] = None, nbins: int = 30,
              title: Optional[str] = None, vline: Optional[float] = None, vline_label: str = "") -> go.Figure:
    if not _need(df, [x]):
        return empty_figure(f"'{x}' not available")
    fig = px.histogram(df, x=x, color=color if color in df.columns else None, nbins=nbins,
                       barmode="overlay", opacity=0.8, color_discrete_map=_color_map(color),
                       color_discrete_sequence=SEQUENCE)
    if vline is not None:
        fig.add_vline(x=vline, line_dash="dash", line_color=PALETTE["orange"],
                      annotation_text=vline_label, annotation_font_color=PALETTE["orange"])
    return style(fig, title)


def bar(df: pd.DataFrame, x: str, y: str, color: Optional[str] = None, title: Optional[str] = None,
        orientation: str = "v", text: Optional[str] = None, barmode: str = "relative") -> go.Figure:
    if not _need(df, [x, y]):
        return empty_figure()
    fig = px.bar(df, x=x, y=y, color=color if color and color in df.columns else None,
                 orientation=orientation, text=text, barmode=barmode,
                 color_discrete_map=_color_map(color), color_discrete_sequence=SEQUENCE)
    if text:
        fig.update_traces(textposition="outside", cliponaxis=False)
    return style(fig, title)


def donut(counts: dict, title: Optional[str] = None, color_map: Optional[dict] = None) -> go.Figure:
    counts = {k: v for k, v in (counts or {}).items() if v}
    if not counts:
        return empty_figure()
    labels = list(counts)
    colors = [(color_map or {}).get(k, SEQUENCE[i % len(SEQUENCE)]) for i, k in enumerate(labels)]
    fig = go.Figure(go.Pie(labels=labels, values=list(counts.values()), hole=0.58,
                           marker=dict(colors=colors, line=dict(color=PALETTE["bg"], width=2)),
                           textinfo="label+value", sort=False))
    return style(fig, title, height=340)


def scatter(df: pd.DataFrame, x: str, y: str, color: Optional[str] = None, size: Optional[str] = None,
            hover: Optional[list] = None, title: Optional[str] = None, diagonal: bool = False,
            log_x: bool = False, log_y: bool = False) -> go.Figure:
    if not _need(df, [x, y]):
        return empty_figure()
    plot_df = df.copy()
    if size and size in plot_df.columns:
        plot_df[size] = pd.to_numeric(plot_df[size], errors="coerce").clip(lower=0).fillna(0)
    fig = px.scatter(plot_df, x=x, y=y, color=color if color and color in plot_df.columns else None,
                     size=size if size and size in plot_df.columns else None, size_max=18,
                     hover_name="location_id" if "location_id" in plot_df.columns else None,
                     hover_data=[h for h in (hover or []) if h in plot_df.columns],
                     color_discrete_map=_color_map(color), color_discrete_sequence=SEQUENCE,
                     log_x=log_x, log_y=log_y, opacity=0.8)
    if diagonal:
        lo = float(min(plot_df[x].min(), plot_df[y].min()))
        hi = float(max(plot_df[x].max(), plot_df[y].max()))
        fig.add_trace(go.Scatter(x=[lo, hi], y=[lo, hi], mode="lines", name="production = demand",
                                 line=dict(color=PALETTE["muted"], dash="dash")))
    return style(fig, title, height=420)


def box(df: pd.DataFrame, x: str, y: str, color: Optional[str] = None, title: Optional[str] = None) -> go.Figure:
    if not _need(df, [x, y]):
        return empty_figure()
    fig = px.box(df, x=x, y=y, color=color or x, points="outliers",
                 color_discrete_map=_color_map(color), color_discrete_sequence=SEQUENCE)
    fig.update_layout(showlegend=False)
    return style(fig, title)


def score_breakdown(ranked: pd.DataFrame, top_n: int = 15, title: Optional[str] = None) -> go.Figure:
    """Stacked contributions (points) of the four Stage 5 criteria."""
    cols = {"geological_potential_pts": "Geological potential", "resource_quality_pts": "Resource quality",
            "resource_confidence_pts": "Resource confidence", "production_supply_risk_pts": "Production/supply risk"}
    if not _need(ranked, list(cols) + ["location_id"]):
        return empty_figure("No Stage 5 results")
    d = ranked.head(top_n).iloc[::-1]
    fig = go.Figure()
    for (col, label), color in zip(cols.items(), [PALETTE["green"], PALETTE["orange"], PALETTE["blue"], PALETTE["amber"]]):
        fig.add_trace(go.Bar(y=d["location_id"], x=d[col], name=label, orientation="h", marker_color=color,
                             hovertemplate="%{y}: %{x:.1f} pts<extra>" + label + "</extra>"))
    fig.update_layout(barmode="stack", xaxis_title="Strategic priority points (0–100)")
    return style(fig, title, height=max(320, 26 * len(d) + 110))


def criterion_waterfall(breakdown: dict, title: Optional[str] = None) -> go.Figure:
    labels = {"geological_potential": "Geological", "resource_quality": "Resource quality",
              "resource_confidence": "Confidence", "production_supply_risk": "Production/supply risk"}
    keys = [k for k in labels if k in (breakdown or {})]
    if not keys:
        return empty_figure()
    vals = [breakdown[k]["contribution_points"] for k in keys]
    fig = go.Figure(go.Waterfall(
        x=[labels[k] for k in keys] + ["Total"], y=vals + [sum(vals)],
        measure=["relative"] * len(keys) + ["total"],
        text=[f"{v:.1f}" for v in vals] + [f"{sum(vals):.1f}"], textposition="outside",
        increasing=dict(marker=dict(color=PALETTE["green"])),
        totals=dict(marker=dict(color=PALETTE["orange"])),
        connector=dict(line=dict(color=PALETTE["border"])),
    ))
    fig.update_layout(yaxis_title="Points", yaxis_range=[0, 105])
    return style(fig, title, height=360)


def range_bars(df: pd.DataFrame, label: str, low: str, base: str, high: str,
               title: Optional[str] = None, color_col: Optional[str] = None) -> go.Figure:
    """Low/base/high estimate as bars with asymmetric error bars."""
    if not _need(df, [label, low, base, high]):
        return empty_figure()
    colors = [CATEGORY_COLORS.get(c, PALETTE["orange"]) for c in df[color_col]] if color_col in (df.columns if color_col else []) else PALETTE["orange"]
    fig = go.Figure(go.Bar(
        x=df[label], y=df[base], marker_color=colors, name="Base",
        error_y=dict(type="data", symmetric=False, array=(df[high] - df[base]), arrayminus=(df[base] - df[low]),
                     color=PALETTE["text"], thickness=1.4, width=6),
        hovertemplate="%{x}<br>base %{y:.2f}<extra></extra>",
    ))
    return style(fig, title)


def sensitivity_chart(runs: list, title: Optional[str] = None) -> go.Figure:
    if not runs:
        return empty_figure("No sensitivity results")
    df = pd.DataFrame(runs)
    df["scenario"] = df["criterion"].str.replace("_", " ") + " " + df["change"]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=df["scenario"], y=df["top10_overlap"], name="Top-10 overlap (of 10)",
                         marker_color=PALETTE["green"]))
    fig.add_trace(go.Scatter(x=df["scenario"], y=df["spearman_vs_baseline"], name="Spearman ρ",
                             yaxis="y2", mode="lines+markers", line=dict(color=PALETTE["orange"])))
    fig.update_layout(yaxis=dict(title="Top-10 overlap", range=[0, 10.5]),
                      yaxis2=dict(title="Spearman ρ", overlaying="y", side="right", range=[0, 1.05], showgrid=False),
                      xaxis_tickangle=-30)
    return style(fig, title, height=400)


def grouped_metric_bars(groups: dict, metrics: dict, title: Optional[str] = None) -> go.Figure:
    """groups: {name: {metric: value}}; metrics: {metric_key: label}."""
    if not groups:
        return empty_figure()
    fig = go.Figure()
    for (key, label), color in zip(metrics.items(), [PALETTE["blue"], PALETTE["orange"], PALETTE["red"], PALETTE["green"]]):
        fig.add_trace(go.Bar(x=list(groups), y=[g.get(key, 0) for g in groups.values()], name=label, marker_color=color))
    fig.update_layout(barmode="group")
    return style(fig, title)


def stacked_counts(groups: dict, count_key: str, order: list, color_map: dict, title: Optional[str] = None) -> go.Figure:
    if not groups:
        return empty_figure()
    fig = go.Figure()
    for level in order:
        fig.add_trace(go.Bar(x=list(groups), y=[g[count_key].get(level, 0) for g in groups.values()],
                             name=level, marker_color=color_map.get(level)))
    fig.update_layout(barmode="stack")
    return style(fig, title)


# ---------------------------------------------------------------------------
# REAL Bharveli exploration targets (team pipeline) — no simulated values used
# ---------------------------------------------------------------------------
PRIORITY_COLORS = {"high": PALETTE["teal"], "medium": PALETTE["amber"], "low": PALETTE["slate"]}

# Basemap: CARTO "Dark Matter" raster tiles (OpenStreetMap data) on Plotly's blank built-in "white-bg" style,
# which also supplies the fonts for the target labels. The remote "carto-darkmatter" vector style was replaced
# because its attribution link has no target="_blank": on Streamlit Community Cloud (the app runs inside a
# frame) clicking it loaded www.openstreetmap.org inside the app frame -> "refused to connect"
# (OSM sends X-Frame-Options: SAMEORIGIN). The required credit is kept; its links now open in a new tab.
BASEMAP_STYLE = "white-bg"
BASEMAP_TILES = [f"https://{s}.basemaps.cartocdn.com/dark_all/{{z}}/{{x}}/{{y}}.png" for s in "abcd"]
BASEMAP_ATTRIBUTION = (
    '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">'
    'OpenStreetMap</a> contributors © <a href="https://carto.com/attributions" target="_blank" '
    'rel="noopener noreferrer">CARTO</a>')
BASEMAP_LAYER = dict(below="traces", sourcetype="raster", source=BASEMAP_TILES,
                     sourceattribution=BASEMAP_ATTRIBUTION)


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


def target_map(targets: pd.DataFrame, polygons: dict, workings: Optional[list] = None,
               selected: Optional[str] = None, title: Optional[str] = None) -> go.Figure:
    """Interactive tile map of the real target polygons (actual GeoJSON lon/lat)."""
    if targets is None or targets.empty or not polygons:
        return empty_figure("No Bharveli targets loaded")
    fig = go.Figure()
    for w in workings or []:
        lon, lat = zip(*w["ring"])
        fig.add_trace(go.Scattermap(lon=list(lon), lat=list(lat), mode="lines", fill="toself",
                                    fillcolor=_rgba(PALETTE["orange"], 0.10), line=dict(color=PALETTE["orange"], width=2),
                                    name=f"Known working: {w['name']}", hoverinfo="name"))
    for _, t in targets.iterrows():
        lon, lat = [], []
        for ring in polygons.get(t.target_id, []):
            lon += [p[0] for p in ring] + [None]
            lat += [p[1] for p in ring] + [None]
        color = PRIORITY_COLORS.get(str(t.priority).lower(), PALETTE["slate"])
        is_sel = t.target_id == selected
        fig.add_trace(go.Scattermap(
            lon=lon, lat=lat, mode="lines", fill="toself",
            fillcolor=_rgba(PALETTE["orange"] if is_sel else color, 0.55 if is_sel else 0.35),
            line=dict(color=PALETTE["orange"] if is_sel else color, width=3 if is_sel else 1),
            name=f"{t.target_id} ({t.priority})", legendgroup=str(t.priority), hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scattermap(
        lon=targets.centroid_lon, lat=targets.centroid_lat, mode="markers+text",
        marker=dict(size=[14 if i == selected else 9 for i in targets.target_id],
                    color=[PALETTE["orange"] if i == selected else PRIORITY_COLORS.get(str(p).lower(), PALETTE["slate"])
                           for i, p in zip(targets.target_id, targets.priority)]),
        text=targets.target_id, textposition="top right", textfont=dict(color=PALETTE["text"], size=11),
        customdata=targets[["rank", "score", "area_ha", "uncertainty", "dist_to_known_working_m", "priority"]].values,
        hovertemplate=("<b>%{text}</b> (rank %{customdata[0]})<br>score %{customdata[1]:.4f} · priority %{customdata[5]}"
                       "<br>area %{customdata[2]:.2f} ha · uncertainty %{customdata[3]:.4f}"
                       "<br>distance to known working %{customdata[4]:.0f} m<extra></extra>"),
        name="Target centroids"))
    fig.update_layout(map=dict(style=BASEMAP_STYLE, layers=[BASEMAP_LAYER], zoom=12.2,
                               center=dict(lat=float(targets.centroid_lat.mean()), lon=float(targets.centroid_lon.mean()))))
    fig = style(fig, title, height=560)
    fig.update_layout(margin=dict(l=0, r=0, t=40 if title else 0, b=0),
                      legend=dict(orientation="h", y=0.01, x=0.01, bgcolor="rgba(15,20,28,0.7)"))
    return fig


def target_ranking(targets: pd.DataFrame, selected: Optional[str] = None, title: Optional[str] = None) -> go.Figure:
    """Horizontal bar ranking by actual score, with the model's uncertainty as error bars."""
    if targets is None or targets.empty:
        return empty_figure("No Bharveli targets loaded")
    d = targets.sort_values("score")
    colors = [PALETTE["orange"] if i == selected else PRIORITY_COLORS.get(str(p).lower(), PALETTE["slate"])
              for i, p in zip(d.target_id, d.priority)]
    fig = go.Figure(go.Bar(
        x=d.score, y=d.target_id, orientation="h", marker_color=colors,
        error_x=dict(type="data", array=d.uncertainty, color=PALETTE["muted"], thickness=1.2, width=4),
        text=[f"{s:.4f}" for s in d.score], textposition="outside", cliponaxis=False,
        customdata=d[["rank", "priority", "uncertainty"]].values,
        hovertemplate="%{y}: score %{x:.4f} ± %{customdata[2]:.4f} (rank %{customdata[0]}, %{customdata[1]})<extra></extra>"))
    lo = float((d.score - d.uncertainty).min()); hi = float((d.score + d.uncertainty).max())
    fig.update_layout(xaxis=dict(title="Relative prospectivity score (uncalibrated percentile, not a probability)",
                                 range=[max(0.0, lo - 0.01), min(1.0, hi + 0.02)]), showlegend=False)
    return style(fig, title, height=max(360, 30 * len(d) + 120))


def shap_bar(drivers: pd.DataFrame, title: Optional[str] = None) -> go.Figure:
    """Actual SHAP contributions: positive drivers in teal, negative in red."""
    if drivers is None or drivers.empty:
        return empty_figure("No SHAP contributions available for this target")
    d = drivers.sort_values("shap")
    fig = go.Figure(go.Bar(
        x=d.shap, y=d.feature + " (" + d.modality.astype(str) + ")", orientation="h",
        marker_color=[PALETTE["teal"] if v > 0 else PALETTE["red"] for v in d.shap],
        text=[f"{v:+.4f}" for v in d.shap], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: SHAP %{x:+.4f}<extra></extra>"))
    fig.add_vline(x=0, line_color=PALETTE["muted"])
    fig.update_layout(xaxis_title="SHAP contribution to the target score", showlegend=False)
    return style(fig, title, height=max(300, 34 * len(d) + 110))


# ---------------------------------------------------------------------------
# REAL_BHARVELI agent / Decision Engine outputs, execution trace, synthetic validation
# ---------------------------------------------------------------------------
REAL_TIER_COLORS = {"TIER_1_FOLLOW_UP": PALETTE["teal"], "TIER_2_FOLLOW_UP": PALETTE["amber"],
                    "TIER_3_LOW_RELATIVE_EVIDENCE": PALETTE["slate"]}
CRITERION_COLORS = {"prospectivity": PALETTE["orange"], "geologic_setting": PALETTE["green"],
                    "surface_analogue": PALETTE["teal"], "certainty": PALETTE["blue"],
                    "brownfield_proximity": "#B07CC6", "evidence_completeness": PALETTE["slate"]}
MODALITY_COLORS = {"structure": PALETTE["orange"], "optical": PALETTE["teal"], "sar": PALETTE["blue"],
                   "terrain": PALETTE["green"], "unknown": PALETTE["slate"]}
STATUS_COLORS = {"SUCCESS": PALETTE["teal"], "PARTIAL": PALETTE["amber"], "FAILED": PALETTE["red"]}


def contribution_stack(ranked: pd.DataFrame, title: Optional[str] = None) -> go.Figure:
    """Composite score of each target split into weighted criterion contributions (sums to the score)."""
    cols = [c for c in ranked.columns if c.startswith("contrib_")] if ranked is not None else []
    if not cols:
        return empty_figure("No Decision Engine contributions available")
    d = ranked.sort_values("composite_score")
    fig = go.Figure()
    for c in cols:
        k = c.replace("contrib_", "")
        fig.add_trace(go.Bar(x=d[c], y=d.target_id, orientation="h", name=k.replace("_", " "),
                             marker_color=CRITERION_COLORS.get(k, PALETTE["slate"]),
                             hovertemplate="%{y} · " + k + ": %{x:.4f}<extra></extra>"))
    fig.update_layout(barmode="stack", xaxis_title="Composite decision score (sum of weighted criteria, 0–1)")
    return style(fig, title, height=max(380, 28 * len(d) + 140))


def rank_interval_chart(ranked: pd.DataFrame, title: Optional[str] = None) -> go.Figure:
    """Monte-Carlo rank interval (5th–95th percentile) and median rank per target."""
    if not _need(ranked, ["target_id", "median_mc_rank", "rank_p05", "rank_p95"]):
        return empty_figure("No rank-stability results")
    d = ranked.sort_values("rank", ascending=False)
    fig = go.Figure()
    fig.add_trace(go.Bar(y=d.target_id, x=d.rank_p95 - d.rank_p05 + 0.05, base=d.rank_p05, orientation="h",
                         marker_color=[_rgba(REAL_TIER_COLORS.get(t, PALETTE["slate"]), 0.55) for t in d.decision_tier],
                         customdata=d[["rank_p05", "rank_p95"]].values, name="5–95 % rank interval",
                         hovertemplate="%{y}: rank %{customdata[0]}–%{customdata[1]}<extra></extra>"))
    fig.add_trace(go.Scatter(y=d.target_id, x=d.median_mc_rank, mode="markers", name="median rank",
                             marker=dict(color=PALETTE["orange"], size=10, symbol="diamond"),
                             customdata=d[["rank", "top5_frequency"]].values,
                             hovertemplate="%{y}: median rank %{x} · deterministic rank %{customdata[0]} · "
                                           "top-5 in %{customdata[1]:.0%} of draws<extra></extra>"))
    fig.update_layout(xaxis=dict(title="Rank under the model's stated uncertainty (1 = best)", autorange="reversed",
                                 dtick=1))
    return style(fig, title, height=max(380, 28 * len(d) + 140))


def feature_importance_bar(importance: list, title: Optional[str] = None, top: int = 12) -> go.Figure:
    if not importance:
        return empty_figure("No SHAP feature importance available")
    d = pd.DataFrame(importance[:top]).iloc[::-1]
    fig = go.Figure(go.Bar(x=d.abs_sum, y=d.feature, orientation="h",
                           marker_color=[MODALITY_COLORS.get(m, PALETTE["slate"]) for m in d.modality],
                           customdata=d[["modality", "n_targets", "n_positive", "n_negative", "mean_abs_shap"]].values,
                           hovertemplate="%{y} (%{customdata[0]}): sum |SHAP| %{x:.3f} · in %{customdata[1]} targets "
                                         "(+%{customdata[2]} / -%{customdata[3]}) · mean |SHAP| %{customdata[4]:.3f}<extra></extra>"))
    fig.update_layout(xaxis_title="Sum of |SHAP| over the 15 targets (model output units, not %)")
    return style(fig, title, height=max(340, 26 * len(d) + 120))


def modality_share_bar(share: dict, title: Optional[str] = None) -> go.Figure:
    if not share:
        return empty_figure("No modality data")
    fig = go.Figure(go.Bar(x=list(share), y=list(share.values()),
                           marker_color=[MODALITY_COLORS.get(k, PALETTE["slate"]) for k in share],
                           text=[f"{v:.0%}" for v in share.values()], textposition="outside", cliponaxis=False))
    fig.update_layout(yaxis=dict(title="Share of total |SHAP|", tickformat=".0%"), showlegend=False)
    return style(fig, title, height=320)


def execution_gantt(trace: pd.DataFrame, title: Optional[str] = None) -> go.Figure:
    """Agent execution timeline: bar from start to end (ms after the first agent started)."""
    if trace is None or trace.empty or trace.start.isna().all():
        return empty_figure("No execution trace")
    t0 = trace.start.min()
    start_ms = (trace.start - t0).dt.total_seconds() * 1000
    fig = go.Figure(go.Bar(
        y=trace.agent, x=(trace.duration_s * 1000).clip(lower=0.5), base=start_ms, orientation="h",
        marker_color=[STATUS_COLORS.get(s, PALETTE["slate"]) for s in trace.status],
        customdata=trace[["status", "duration_s", "attempts", "step"]].values,
        hovertemplate="%{y} [%{customdata[3]}]<br>status %{customdata[0]} · %{customdata[1]:.4f} s · "
                      "attempts %{customdata[2]}<extra></extra>"))
    fig.update_layout(xaxis_title="Milliseconds after the first agent started", yaxis=dict(autorange="reversed"),
                      showlegend=False)
    return style(fig, title, height=max(300, 46 * len(trace) + 110))


def official_series_chart(context: dict, title: Optional[str] = None) -> go.Figure:
    """Official India production / imports (bars) and import dependence (line, right axis)."""
    if not context:
        return empty_figure("Official production panel not available")
    fig = go.Figure()
    for key, name, color in (("india_production_t", "India production (official)", PALETTE["teal"]),
                             ("india_imports_t", "India imports (official)", PALETTE["orange"])):
        s = context.get(key) or {}
        fig.add_trace(go.Bar(x=list(s), y=[v["value_t"] / 1e6 for v in s.values()], name=name, marker_color=color,
                             customdata=[[v["status"], v["source"]] for v in s.values()],
                             hovertemplate="%{x}: %{y:.2f} Mt (%{customdata[0]})<br>%{customdata[1]}<extra></extra>"))
    dep = context.get("import_dependence_ratio") or {}
    fig.add_trace(go.Scatter(x=list(dep), y=list(dep.values()), name="Import dependence", yaxis="y2",
                             mode="lines+markers", line=dict(color=PALETTE["amber"], width=3)))
    fig.update_layout(barmode="group", yaxis=dict(title="Million tonnes of ore"),
                      yaxis2=dict(title="imports / apparent supply", overlaying="y", side="right", range=[0, 1],
                                  tickformat=".0%", showgrid=False))
    return style(fig, title, height=400)


def ks_bar(dist_tests: list, title: Optional[str] = None) -> go.Figure:
    if not dist_tests:
        return empty_figure("No distribution tests")
    d = pd.DataFrame(dist_tests).sort_values("ks_statistic")
    fig = go.Figure(go.Bar(x=d.ks_statistic, y=d.column, orientation="h",
                           marker_color=[PALETTE["amber"] if p < 0.05 else PALETTE["teal"] for p in d.ks_pvalue],
                           customdata=d[["ks_pvalue", "wasserstein_in_seed_sd"]].values,
                           hovertemplate="%{y}: KS %{x:.3f} · p %{customdata[0]:.3f} · "
                                         "Wasserstein %{customdata[1]:.3f} SD<extra></extra>"))
    fig.update_layout(xaxis_title="Kolmogorov–Smirnov statistic (0 = identical distributions)", showlegend=False)
    return style(fig, title, height=max(320, 26 * len(d) + 110))


def correlation_diff_heatmap(seed: dict, syn: dict, title: Optional[str] = None) -> go.Figure:
    if not seed or not syn:
        return empty_figure("No correlation matrices")
    a = pd.DataFrame(seed)
    b = pd.DataFrame(syn).reindex(index=a.index, columns=a.columns)
    diff = (b - a).round(3)
    fig = go.Figure(go.Heatmap(z=diff.values, x=list(diff.columns), y=list(diff.index), zmid=0, zmin=-0.3, zmax=0.3,
                               colorscale=[[0, PALETTE["red"]], [0.5, PALETTE["panel_2"]], [1, PALETTE["teal"]]],
                               colorbar=dict(title="Δr"),
                               hovertemplate="%{y} ~ %{x}: Δr %{z:+.3f}<extra></extra>"))
    return style(fig, title, height=520)


def zone_compare_bar(zones: list, var: str = "manganese_grade_pct", title: Optional[str] = None) -> go.Figure:
    if not zones:
        return empty_figure("No zone comparison")
    d = pd.DataFrame(zones)
    fig = go.Figure([go.Bar(x=d.zone, y=d[f"seed_mean_{var}"], name="Simulated seed", marker_color=PALETTE["amber"]),
                     go.Bar(x=d.zone, y=d[f"synthetic_mean_{var}"], name="Synthetic (generated)", marker_color=PALETTE["blue"])])
    fig.update_layout(barmode="group", yaxis_title=f"Mean {var}")
    return style(fig, title, height=360)
