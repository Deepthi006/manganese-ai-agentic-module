# Installation and Execution Guide

All commands are run from the project root (the folder containing `app.py`). They were verified on
Windows 11 with Python 3.11.9 during Stage 7. Bash and PowerShell forms are given where they differ.

---

## 1. Required software

| Software | Requirement | Verified version |
|---|---|---|
| Python | 3.10 or newer (the code uses `X | Y` type hints) | 3.11.9 |
| pip | recent | — |
| Web browser | any modern browser for the dashboard | — |

### Python packages

| Package | Needed for | Verified version |
|---|---|---|
| numpy, pandas | everything | 2.3.3, 2.3.3 |
| streamlit (≥ 1.40, < 2) | dashboard | 1.50.0 |
| plotly | dashboard charts | 6.3.0 |
| pytest | tests | 9.2.0 |
| matplotlib, seaborn | Stage 2 quality plots (imported by `generative_ai/quality_evaluation.py`) | 3.10.8, 0.13.2 |
| scipy, scikit-learn | listed in requirements; not required by agents, engine or dashboard | 1.16.2, 1.7.2 |
| sdv, ctgan, torch | **Stage 2 only — installed in a separate venv (§3, Option C); not needed for Stages 1, 3–6** | 1.11.0, 0.9.1, 2.2.2+cpu (in `mn-stage2`) |

No paid LLM API is required. The `anthropic` package listed in `requirements.txt` is optional and is
not imported by any module.

## 2. Environment setup

```bash
# Bash (Git Bash / macOS / Linux)
python -m venv .venv
source .venv/bin/activate          # Windows Git Bash: source .venv/Scripts/activate
```

```powershell
# PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

## 3. Installation

### Option A — Stages 1, 3, 4, 5, 6 and tests (recommended; does not install SDV/CTGAN)

```bash
pip install numpy pandas plotly "streamlit>=1.40,<2" pytest matplotlib seaborn
```

This is the package set that the Stage 7 verification used (see versions above).

### Option B — full `requirements.txt`

```bash
pip install -r requirements.txt
```

**Caution.** `requirements.txt` pins older versions (for example `numpy==1.26.4`, `pandas==2.2.2`,
`sdv==1.11.0`, `ctgan==0.9.1`) that differ from the verified environment, and it installs SDV and
CTGAN. This combination has **not** been verified as a single environment for all stages. `pytest`
is not listed in `requirements.txt` and must be installed separately (`pip install pytest`).

### Option C — Stage 2 synthetic data generation (separate environment, verified)

SDV 1.11.0 requires NumPy < 2, so Stage 2 runs in its own virtual environment, created outside the
OneDrive-synchronised project folder (about 1.8 GB, mostly PyTorch). Verified with Python 3.11.9:

```powershell
python -m venv C:\Users\<user>\venvs\mn-stage2
$py = "C:\Users\<user>\venvs\mn-stage2\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install numpy==1.26.4 pandas==2.2.2 scipy==1.13.0 scikit-learn==1.5.0 matplotlib==3.9.0 seaborn==0.13.2 torch==2.2.2 sdv==1.11.0 ctgan==0.9.1 pytest
& $py -m pip check          # verified: "No broken requirements found."
```

pip resolved rdt 1.22.0, copulas 0.9.2, sdmetrics 0.13.0 and deepecho 0.5.0 as dependencies.
The main environment is not changed by this; downstream stages only read the generated CSV.

## 4. Running the project

| Purpose | Command | Writes files? |
|---|---|---|
| Check Stage 1 artefacts (read-only) | `python verify_stage1.py` | No |
| Run the Stage 4 orchestrator (6 agents) | `python run_stage4.py` | Yes — `outputs/reports/orchestration_report_<timestamp>.json` |
| …without saving | `python run_stage4.py --no-report` | No |
| Orchestrator module directly | `python engine/orchestrator.py --no-report` (options: `--dataset PATH`, `--workers N`) | No (with `--no-report`) |
| Run Stage 4 + Stage 5 Decision Engine | `python run_stage5.py` | Yes — `outputs/decision_engine/decision_report_*.json` and `ranked_targets_*.csv` |
| …without saving | `python run_stage5.py --no-save` | No |
| Use a saved Stage 4 report | `python run_stage5.py --from-report outputs/reports/orchestration_report_20261129T120456Z.json --no-save` | No |
| Other scenario | `python run_stage5.py --scenario risk_averse --no-save` (scenarios: `baseline`, `geology_focus`, `risk_averse`, `stage4_equivalent_risk`) | No |
| Supply-shortage interpretation | `python run_stage5.py --supply-effect neutral --no-save` (`increase`, `decrease`, `neutral`) | No |
| Windows batch runner (Stage 4 + its tests) | `run_stage4.bat` | Yes — saves a report; ends with `pause` |

> **Do not run `python data_generation/simulate_dataset.py` unless you intend to regenerate the
> dataset.** It overwrites `data/simulated/manganese_simulated_dataset.csv` and
> `dataset_metadata.json` (new timestamps), which changes the saved reports' reference data.

**Stage 2 commands** (run with the `mn-stage2` interpreter from the project root):

| Purpose | Command | Writes files? |
|---|---|---|
| Generate synthetic data (default `zone_hierarchical`) | `$env:PYTHONIOENCODING="utf-8"; C:\Users\<user>\venvs\mn-stage2\Scripts\python.exe generative_ai\data_generator.py` | Yes — overwrites `data/synthetic/*` and `outputs/stage2_plots/*` |
| Other strategy (comparison) | `... data_generator.py --strategy zone_conditional` or `--strategy single` | Yes (overwrites the same files) |
| Optional CTGAN comparison | `... data_generator.py --ctgan` | Yes — **not run / not verified** |

`PYTHONIOENCODING=utf-8` is needed on Windows because the quality summary prints non-ASCII symbols.

## 5. Running the tests

| Suite | Command | Result (30 Nov 2026) |
|---|---|---|
| Everything, main environment | `python -m pytest tests -v` | 339 passed, 38 skipped (SDV-dependent), 0 failed |
| Stage 1 — dataset | `python -m pytest tests/test_stage1_data.py -v` | 25 passed |
| Stage 2 — main suite, **in `mn-stage2`** | `<mn-stage2 python> -m pytest tests/test_stage2_synthetic.py -v` | 55 passed |
| Stage 2 — `zone_hierarchical`, in `mn-stage2` | `<mn-stage2 python> -m pytest tests/test_stage2_hierarchical.py -v` | 38 passed |
| Stage 2 — `zone_conditional`, in `mn-stage2` | `<mn-stage2 python> -m pytest tests/test_stage2_zone_conditional.py -v` | 30 passed, **1 failed** (known: that comparison strategy's boundary mass 2.2 % > 2 %) |
| Stage 3 — individual agents* | `python -m pytest "tests/test_stage4_orchestration.py::TestIndividualAgents" -v` | 9 passed |
| Stage 4 — orchestration | `python -m pytest tests/test_stage4_orchestration.py -v` | 48 passed (includes the 9 above) |
| Stage 5 — Decision Engine | `python -m pytest tests/test_stage5_decision_engine.py -v` | 68 passed |
| Stage 6 — dashboard | `python -m pytest tests/test_stage6_dashboard.py -v` | 87 passed |

In the main environment the SDV-dependent Stage 2 tests are skipped (36 in the main suite; the two
strategy test files skip as whole modules).

\* There is no separate `test_stage3_agents.py`; individual agent tests live in the Stage 4 file.

Side effect to be aware of: the Stage 4 suite rewrites
`outputs/reports/orchestration_report_TEST-SAVE.json`, `…TEST-JSON.json` and `…TEST-DISCLAIMER.json`
on every run. The Stage 5 and Stage 6 suites write only to pytest temporary folders.

## 6. Launching the Streamlit dashboard

```bash
streamlit run app.py
```

Open **http://localhost:8501**. Options:

```bash
streamlit run app.py --server.port 8502          # different port
streamlit run app.py --server.headless true      # do not open a browser automatically
```

Typical workflow: **Overview** → **Dataset Management** (validate or upload) → **Agentic AI Control
Centre** → *Run Analysis* → **Decision Engine** → **Recommendations & Reports** (downloads) →
**Human Review**.

To keep review decisions in a different database file:

```bash
MANGANESE_REVIEW_DB=/path/to/reviews.db streamlit run app.py          # Bash
$env:MANGANESE_REVIEW_DB="C:\path\reviews.db"; streamlit run app.py   # PowerShell
```

## 7. Common errors and solutions

| Symptom | Cause | Solution |
|---|---|---|
| `ModuleNotFoundError: No module named 'agents'` (or `engine`, `decision_engine`, `dashboard`) | Command run from another folder | `cd` to the project root first; use `python -m pytest`, not bare `pytest`, from the root |
| `UnicodeEncodeError: 'charmap' codec can't encode character` when piping or redirecting output on Windows | Console code page cannot encode characters such as "≥" or "—" | Bash: `export PYTHONIOENCODING=utf-8`; PowerShell: `$env:PYTHONIOENCODING="utf-8"` |
| `AttributeError: module 'streamlit' has no attribute 'navigation'` or `segmented_control` | Streamlit older than 1.40 (the old `requirements.txt` pin was 1.35.0) | `pip install "streamlit>=1.40,<2"` |
| `streamlit: command not found` | Scripts folder not on PATH | `python -m streamlit run app.py` |
| Port 8501 already in use | Another Streamlit instance running | `streamlit run app.py --server.port 8502` |
| Dashboard pages say "No successful analysis is available yet" | No usable saved Stage 4 report | Open **Agentic AI Control Centre** and click **Run Analysis** |
| Upload rejected / validation FAILED | Missing required column, invalid file type, empty file, or < 10 rows | Check the 16 required columns in `SYSTEM_ARCHITECTURE.md` §6; upload `.csv` or `.json` |
| "An analysis run is already in progress" | Duplicate-run protection | Wait for the current run to finish |
| Stage 2 page shows a status other than `VERIFIED_AGAINST_SIMULATED_SEED` | Synthetic output missing, or the saved quality report does not meet every acceptance criterion | Regenerate with the default strategy in `mn-stage2`; the page lists the failing criteria |
| Generate button disabled on the dashboard | SDV is not installed in the main environment (by design) | Generate in `mn-stage2` (§4) |
| Stage 2 tests skipped | Run in the main environment (no SDV) | Run them with the `mn-stage2` interpreter |
| `QuotaNotMetError` or "Degenerate fitted marginals" during generation | Rejection sampling could not fill a quota, or a fitted marginal collapsed | Reported as an error by design (never silently clamped); investigate before retrying |
| `DecisionInputError: Dataset manganese_grade_pct does not match …` | Stage 4 report produced from a different dataset than the one supplied | Pass the matching dataset with `--dataset`, or re-run Stage 4 |
| `PytestRemovedIn10Warning` (4 warnings) | Class-scoped fixtures in the Stage 4 test file use a deprecated pattern | Harmless with pytest 9; must be updated before pytest 10 |

## Upgrade (30 November 2026): new commands

```
pip install -r requirements.txt          # plotly pin fixed to >=5.24 (needed for the Bharveli map)
python run_real_bharveli.py              # six agents on REAL Bharveli data + real Decision Engine (saves outputs/real_bharveli/)
python run_real_bharveli.py --scenario geology_focus --no-save
python generative_ai/validation_report.py      # independent synthetic-data validation (no SDV needed)
python tools/build_submission_reports.py       # regenerate the three submission reports
python -m streamlit run app.py                 # dashboard, 16 pages
python -m pytest tests -q                      # 339 passed, 38 skipped (SDV), 0 failed in the main env
```

The real Bharveli files must be at `incoming_team_data/` (or set `MANGANESE_TEAM_DATA` to their folder). They are
read only. The dashboard runs the six agents on them automatically the first time a Bharveli page opens (cached),
and the **Six-Agent Control Centre → REAL Bharveli run** tab re-runs them on demand.
