"""
tools/build_deploy_package.py
==============================
Builds a clean, self-contained deployment / team-integration copy of the project.

    python tools/build_deploy_package.py                     # -> ../Manganese_AI_Capstone_DEPLOY/manganese-ai-app
    python tools/build_deploy_package.py --out D:/somewhere/app

Included: source code (agents, orchestrator, decision engines, adapter, dashboard, generative AI,
data generation, schemas, tools, tests), run scripts, Streamlit config, requirements files, the
simulated + synthetic datasets, Stage 2 outputs needed by the dashboard, docs, VIVA_PREPARATION, and
ONLY the six team files the app reads (copied, never modified).

Excluded: virtual environments, __pycache__, .pytest_cache, final_submission/, the 584 MB team
archive (except the six files), human-review database, test-artefact reports, old saved runs
(fresh reports are regenerated inside the package so they contain project-relative paths only).
"""

import argparse
import hashlib
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE_DIRS = ["agents", "engine", "decision_engine", "integration", "dashboard", "generative_ai", "data_generation",
               "schemas", "tools", "tests", "orchestrator", "generative", "docs", "VIVA_PREPARATION"]
SOURCE_FILES = ["app.py", "run_stage4.py", "run_stage4.bat", "run_stage5.py", "run_real_bharveli.py", "verify_stage1.py",
                "requirements.txt", "requirements-dev.txt", "requirements-stage2.txt", "pytest.ini", ".gitignore", ".gitattributes",
                ".python-version", "README.md", "INTEGRATION_GUIDE.md", "TEAMMATE_HANDOVER.md", "DEPLOYMENT_CHECKLIST.md",
                ".streamlit/config.toml"]
DATA_FILES = ["data/simulated/manganese_simulated_dataset.csv", "data/simulated/dataset_metadata.json",
              "data/synthetic/manganese_synthetic_dataset.csv", "data/synthetic/synthetic_metadata.json",
              "data/synthetic/synthesizer_model.pkl"]
STAGE2_OUTPUT_DIRS = ["outputs/stage2_plots"]
TEAM_FILES = ["processed/vectors/prospectivity_targets.geojson", "manifests/dataset_manifest.json",
              "qa_reports/d1_qc_report.json", "reference/osm_quarries.json", "reference/production_panel.csv",
              "reference/resource_reference.json"]
SKIP_PARTS = {"__pycache__", ".pytest_cache"}


def _copy(src: pathlib.Path, dst: pathlib.Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _rmtree(path: pathlib.Path, attempts: int = 6) -> None:
    """Delete a previous build; retries because OneDrive / antivirus can briefly lock folders on Windows."""
    import os
    import stat
    import time

    def onerror(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    for i in range(attempts):
        shutil.rmtree(path, onerror=onerror)
        if not path.exists():
            return
        time.sleep(1 + i)
    raise SystemExit(f"Could not remove the previous build at {path} (locked). Close programs using it and retry.")


def build(out: pathlib.Path, regenerate: bool = True) -> None:
    if out.exists():
        _rmtree(out)
    for d in SOURCE_DIRS:
        for p in (ROOT / d).rglob("*"):
            if p.is_file() and not (SKIP_PARTS & set(p.parts)) and p.suffix not in (".pyc",):
                _copy(p, out / p.relative_to(ROOT))
    for f in SOURCE_FILES + DATA_FILES:
        if (ROOT / f).exists():
            _copy(ROOT / f, out / f)
        else:
            print(f"  (not found, skipped) {f}")
    for d in STAGE2_OUTPUT_DIRS:
        for p in (ROOT / d).glob("*"):
            _copy(p, out / p.relative_to(ROOT))
    for f in TEAM_FILES:
        src = ROOT / "incoming_team_data" / f
        dst = out / "incoming_team_data" / f
        _copy(src, dst)
        assert hashlib.sha256(src.read_bytes()).hexdigest() == hashlib.sha256(dst.read_bytes()).hexdigest()
    (out / "incoming_team_data" / "README.md").write_text(
        "# Team data subset (read-only copies)\n\nOnly the six files the application reads, copied byte-for-byte from the "
        "team archive (SHA-256 verified at build time). Do not edit them. The full archive (584 MB) is not needed to "
        "run the app. Attribution: Copernicus Sentinel / DEM data; OpenStreetMap contributors (ODbL); IBM / MOIL "
        "official statistics.\n", encoding="utf-8")
    if regenerate:   # fresh reports written by the PACKAGE's own code -> project-relative paths
        py = sys.executable
        env = {**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}

        def run(*cmd):
            r = subprocess.run([py, *cmd], cwd=out, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=env)
            print(f"  regenerate {' '.join(cmd)}: exit {r.returncode}")
            if r.returncode != 0:
                print(r.stdout[-1500:], r.stderr[-1500:])
                raise SystemExit("report regeneration failed")

        # Stage 4 report (loaded by the dashboard at startup) + matching Stage 5 report from that same run
        run("run_stage4.py")
        stage4 = sorted((out / "outputs" / "reports").glob("orchestration_report_*.json"))[-1]
        run("run_stage5.py", "--from-report", stage4.relative_to(out).as_posix())
        run("run_real_bharveli.py")
        run("generative_ai/validation_report.py")
    for junk in out.rglob("__pycache__"):
        shutil.rmtree(junk, ignore_errors=True)
    files = [p for p in out.rglob("*") if p.is_file()]
    print(f"Package built: {out}  ({len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT.parent / "Manganese_AI_Capstone_DEPLOY" / "manganese-ai-app"))
    ap.add_argument("--no-regenerate", action="store_true")
    a = ap.parse_args()
    build(pathlib.Path(a.out), regenerate=not a.no_regenerate)
