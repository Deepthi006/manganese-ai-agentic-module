# Maps and Charts Explained

Label rule used everywhere: **REAL BHARVELI DATA** (teal badge), **SIMULATED DATA** (amber), **SYNTHETIC
(GENERATED) DATA** (blue). Every map page also has a "How to read" box with the same information as below.

---

## Maps

### M1. Bharveli Exploration Map (page *Bharveli Exploration Map*, tab *Map & targets*)
- **Shows:** all 15 real target polygons in the Bharveli study area (5 km around the MOIL mine, Balaghat, MP),
  on the OpenStreetMap street map; centroid dots with dark labels.
- **Colours:** teal = team priority *high*, amber = *medium*, grey = *low*; orange fill = the selected target;
  orange outline = known MOIL Bharveli working (OpenStreetMap way 101272720).
- **Basemap:** the standard OpenStreetMap map (Plotly's built-in `open-street-map` style, no API key):
  roads (SH47, NH543), Balaghat town, Bharveli village, the railway, the Wainganga river and forest areas are
  visible behind the targets. © OpenStreetMap contributors — the credit in the map corner opens in a new tab
  (openstreetmap.org refuses to be displayed inside another site's frame).
- **Values:** hover a dot → rank, score, area (ha), uncertainty, distance to the working. Exact centroid
  coordinates are in the table under the map (e.g. TGT_001 at 21.84940 N, 80.23728 E).
- **Conclude:** where the model's highest-relative-prospectivity areas are, and that most lie close to the
  known mine.
- **Cannot conclude:** that manganese is present, how much, or its grade. Polygons are **model predictions**; only
  the mine outline is an observed, mapped feature.
- **Source:** `incoming_team_data/processed/vectors/prospectivity_targets.geojson`; `reference/osm_quarries.json`.

### M2. Target location map (page *Target Analysis*)
Same map with the chosen target highlighted; explained under the map with its exact centroid.

### M3. Simulated location map (portfolio pages, SIMULATED tab)
- **Shows:** 500 **simulated** locations across Indian geological zones (offline scatter-geo map).
- **Cannot conclude:** anything about real deposits — the coordinates are simulated.

---

## Bharveli charts (REAL)

| Chart (page) | What it displays | Axes / colours | Conclusions | Not concluded |
|---|---|---|---|---|
| **Ranking bar chart** (Map page, *Target ranking*) | team prospectivity score per target with uncertainty error bars | x = score (uncalibrated percentile), y = target; colour = priority | ranking order and that error bars overlap (range only 0.930–0.942) | probability of Mn |
| **SHAP contribution chart** (Map / Target Analysis) | top 5 positive and top 3 negative SHAP drivers of one target | x = SHAP value (model output units); teal = pushes the score up, red = pushes it down | which satellite features drove the model (e.g. lineament density) | percentages or probabilities; causation in the ground |
| **Composite score breakdown** (Target Ranking) | composite decision score split into 6 weighted criteria | x = composite (0–1); one colour per criterion | why a target ranks where it does; proximity separates targets because team scores are nearly equal | that weights are "true" — they are a documented choice |
| **Rank stability (Monte-Carlo)** (Target Ranking, Decision Engine) | rank range (5th–95th percentile) when the score varies within its uncertainty; diamond = median rank | x = rank (1 left = best); bar colour = tier | top five are interchangeable; Tier 3 targets never reach the top 5 | probability of Mn |
| **Sensitivity table** (Target Ranking) | ranking change when each weight is ±20 % | Spearman vs baseline, top-5 overlap, new top-1 | ranking is robust (min Spearman 0.99) | — |
| **Official supply chart** (Production Risk, REAL tab) | India production and imports (bars, Mt) and import dependence (line, %) FY 2018-25 | left axis Mt, right axis % | India depends on imports for ~60–72 % of supply → motivates exploration | anything about a target's future production |
| **Feature importance / modality** (in agent outputs and report) | Σ|SHAP| per feature over 15 targets; share by modality | colour = modality (orange structure, teal optical, blue SAR, green terrain) | structure (DEM lineaments) dominates the model | that structure is mapped geology — it is a DEM proxy |

## Agentic AI charts

| Chart | Displays | Read it as |
|---|---|---|
| **Agent workflow diagram** (Control Centre) | Dataset → 1 → (2, 3, 4) → 5 → 6 → Decision Engine → Human Review | coloured top border = status: teal SUCCESS, amber PARTIAL (evidence unavailable, honest), red FAILED |
| **Execution timeline (Gantt)** (Execution Trace) | each agent's start and duration in ms | overlapping bars = parallel agents 2–4 |
| **Dependency graph** (Execution Trace) | declared step dependencies | arrow = "needs the output of" |
| **Simulated Decision Engine charts** (Decision Engine, SIMULATED tab) | waterfall of criterion contributions, tier counts, risk decomposition | simulated portfolio only |

## Generative AI charts (SYNTHETIC)

| Chart (Synthetic Data Quality) | Displays | Read it as |
|---|---|---|
| **KS statistic bar** | Kolmogorov–Smirnov distance per numeric column | 0 = identical; teal = no detectable difference, amber = p < 0.05 (tonnage, production, demand) |
| **Correlation difference heatmap** | synthetic r − seed r for every pair | dark = unchanged; red/teal = shift; max |Δr| 0.117 |
| **Zone-wise grouped bars** | seed vs synthetic mean per zone | bars close = zone statistics preserved (Spearman 1.0) |
| **Stage 2 plots** | distributions, correlation heatmaps, categories, quality summary | generated by `quality_evaluation.py` |

Cannot conclude from any synthetic chart: real geological validity — similarity is to a **simulated** seed.

## Simulated portfolio charts (SIMULATED)
Resource (grade vs tonnage, contained Mn, categories, uncertainty ranges), Production Risk (production vs demand,
risk categories by zone/stage), Geological (zone statistics, rock types). All values come from the simulated
dataset and are labelled SIMULATED DATA.
