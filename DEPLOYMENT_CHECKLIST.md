# Deployment Checklist

Verified 30 November 2026 on Windows 11, Python 3.11.9, using a clean copy of the deployment package
(`tools/build_deploy_package.py`) in **new virtual environments** created only from this project's requirement files.

## A. Readiness checks

| # | Check | Result |
|---|---|---|
| 1 | Streamlit entry point | `app.py` (theme/server: `.streamlit/config.toml`) ✅ |
| 2 | Runtime dependencies (`requirements.txt`) install in a clean venv | ✅ `pip check`: no broken requirements. Resolved: numpy 2.4.6, pandas 2.3.3, scipy 1.17.1, plotly 6.9.0, streamlit 1.67.0 |
| 3 | Dev dependencies (`requirements-dev.txt`) install in a clean venv | ✅ adds pytest 9.2.0, matplotlib 3.11.2, seaborn 0.13.2 |
| 4 | Stage 2 generation dependencies | separate `requirements-stage2.txt` (SDV 1.11 needs NumPy < 2 — cannot share the runtime env) ✅ |
| 5 | Unused packages removed from runtime | anthropic, python-dotenv, pydantic, fpdf2, openpyxl, tqdm, scikit-learn, sdv, ctgan (→ torch) ✅ |
| 6 | Required data files present (16 checked) | ✅ incl. the 6 team files (byte-identical copies, SHA-256 checked at build) |
| 7 | Machine-specific paths | ✅ code uses project-relative paths only; reports now record relative paths; old absolute-path reports still resolve; Stage 2 outputs' 7 path fields made relative (data unchanged, originals in the pre-upgrade backup) |
| 8 | Secrets / credentials / personal data | ✅ none found (no API keys, tokens, `.env`, e-mail addresses, usernames) in the package; human-review DB excluded |
| 9 | Clean package (no venv, caches, temp files) | ✅ no `__pycache__`, `.pytest_cache`, `.pyc`, `*.db`, virtual environments |
| 10 | Runtime-only environment (no pytest): SIMULATED mode, REAL_BHARVELI mode, Decision Engines, both CLIs, all 16 pages (AppTest), full `app.py`, Stage 2 VERIFIED status, live server health + 16/16 routes, server log | ✅ **32/32 checks passed** |
| 11 | Test suite, clean dev environment | ✅ **339 passed, 0 failed, 38 skipped** (skips = SDV not installed) |
| 12 | Stage 2 suites, SDV environment (`mn-stage2`) | **123 passed, 1 failed** — known `zone_conditional` boundary-mass test (2.2 % vs strict 2 %), non-default comparison strategy; default `zone_hierarchical` 38/38. Not caused by deployment changes; threshold intentionally not relaxed |
| 13 | `incoming_team_data/` source files | ✅ unmodified (0 files changed) |

## B. Issues to address before PUBLIC hosting

| Severity | Issue | Recommendation |
|---|---|---|
| **Must decide** | **No authentication.** Anyone with the URL can view the team's real target data and record human-review decisions under any name. | Host privately (Streamlit Community Cloud *private app* / invited viewers) or add authentication before sharing a public link. |
| **Must decide** | **Team data and official statistics become public** if the GitHub repo / app is public (target polygons near an operating MOIL lease). | Get team agreement; use a private repository. Keep the attribution in `incoming_team_data/README.md` (Copernicus, OpenStreetMap ODbL, IBM/MOIL). |
| **Must fix if reviews matter** | **Human-review database is a local SQLite file.** On Streamlit Community Cloud and similar hosts the filesystem is ephemeral: decisions are lost on restart/redeploy, and are not shared between instances. | Point `MANGANESE_REVIEW_DB` at persistent storage, or replace the store with a hosted database. For demonstrations, local hosting is fine. |
| Known | Live "Run Analysis" writes reports into `outputs/` — also ephemeral on hosts. | Acceptable (reports are reproducible); untick "Save reports" on hosted demos. |
| Known | Map basemap tiles load from the internet (OpenStreetMap tile servers; light academic use is within the OSM tile usage policy). | Polygons still render offline; no action. |
| **Fixed (2)** | CARTO raster tiles (first map fix) returned "API KEY REQUIRED" placeholder tiles — an empty dark background. | Basemap is now Plotly's built-in `open-street-map` style (standard OSM tiles, no key; credit link opens in a new tab); target labels dark for legibility; regression test `test_map_basemap_osm_no_key_frame_safe`. |
| **Fixed (1)** | On Streamlit Community Cloud the Bharveli map showed "www.openstreetmap.org refused to connect": the remote `carto-darkmatter` style's credit link had no `target="_blank"`, so clicking it loaded OSM inside the app frame (OSM sends `X-Frame-Options: SAMEORIGIN`). | Basemap now = CARTO Dark Matter raster tiles on Plotly's built-in `white-bg` style with our own credit links (`target="_blank"`) — `dashboard/components/charts.py` (`BASEMAP_*`); regression test `test_map_basemap_safe_in_frames`. |
| Known | `data/synthetic/synthesizer_model.pkl` is a pickle. | Only load from this trusted repository; it is needed only for the Stage 2 status check. |
| Known | Verified on Python 3.11 only (clean env pulled the newest allowed versions). | Select Python 3.11 on the host (`.python-version`). |
| Info | `final_submission/` historical run reports (folders 04 and 07) still contain the original Windows paths. | They are submission evidence, not part of the deployment package (excluded by `.gitignore`). |

## C. Hosting steps (Streamlit Community Cloud)

1. Build the clean package: `python tools/build_deploy_package.py` (or use `manganese-ai-app.zip`).
2. Create a **private** GitHub repository, then from the package folder:
   ```
   git init
   git add .
   git commit -m "Manganese AI: agentic + generative module"
   git branch -M main
   git remote add origin <your-repo-url>
   git push -u origin main
   ```
3. share.streamlit.io → New app → repository, branch `main`, **main file `app.py`**, Python 3.11.
4. After deploy: open *Project Overview*, *Bharveli Exploration Map*, *Six-Agent Control Centre → REAL run*;
   confirm no red errors.

## D. Re-verify after any change

```
pip install -r requirements-dev.txt
python -m pytest                                  # expect 339 passed, 38 skipped, 0 failed
python run_real_bharveli.py --no-save
python run_stage5.py --no-save
python -m streamlit run app.py
```
