"""
dashboard/services/analysis_service.py
=======================================
Runs / loads the existing Stage 4 orchestrator and Stage 5 Decision Engine.

Nothing is re-implemented: the orchestrator (engine.orchestrator.ManganeseOrchestrator),
its save_report(), and decision_engine.engine.DecisionEngine are called as-is.

Progress: the orchestrator exposes no callback, so it runs in a worker thread
while the caller's thread polls the orchestrator's own log messages
("[STEP 1/4]" …) and reports progress. Only the caller's thread touches the UI.

Concurrency: a process-wide lock prevents duplicate / conflicting runs.
"""

from __future__ import annotations

import json
import logging
import pathlib
import queue
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

import pandas as pd

from dashboard.services import BASE_DIR
from decision_engine.config import get_config
from decision_engine.engine import DecisionEngine
from decision_engine.engine import OUTPUT_DIR as DECISION_DIR
from decision_engine.inputs import DecisionInputError

REPORTS_DIR = BASE_DIR / "outputs" / "reports"
DEFAULT_DATASET = BASE_DIR / "data" / "simulated" / "manganese_simulated_dataset.csv"

AGENT_STEPS = [
    ("step1_validation",     "Data Validation Agent"),
    ("step2_geological",     "Geological Analysis Agent"),
    ("step2_resource",       "Resource Assessment Agent"),
    ("step2_risk",           "Production Risk Assessment Agent"),
    ("step3_decision",       "Exploration Decision Agent"),
    ("step4_recommendation", "Recommendation and Explanation Agent"),
]

_RUN_LOCK = threading.Lock()


class AnalysisBusyError(RuntimeError):
    """Another analysis run is already in progress."""


@dataclass
class AnalysisBundle:
    pipeline_result: Optional[dict]
    decision_report: Optional[dict]
    dataset: Optional[pd.DataFrame]
    dataset_label: str
    source: str                                  # "live run" | "saved reports"
    stage4_report_path: Optional[str] = None
    decision_report_paths: dict = field(default_factory=dict)
    run_log: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    loaded_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def stage4_ok(self) -> bool:
        return bool(self.pipeline_result) and self.pipeline_result.get("status") in ("SUCCESS", "PARTIAL")

    @property
    def run_id(self) -> Optional[str]:
        return (self.pipeline_result or {}).get("run_id")


def is_running() -> bool:
    return _RUN_LOCK.locked()


# ---------------------------------------------------------------------------
# Live run
# ---------------------------------------------------------------------------
class _QueueHandler(logging.Handler):
    def __init__(self, q: "queue.Queue[str]"):
        super().__init__(level=logging.INFO)
        self.q = q

    def emit(self, record):
        try:
            self.q.put_nowait(f"{record.levelname}: {record.getMessage()}")
        except Exception:  # pragma: no cover
            pass


_PROGRESS_MARKERS = [
    ("[STEP 1/4]", 0.10, "Step 1/4 — Data Validation Agent (critical)"),
    ("[STEP 2/4]", 0.25, "Step 2/4 — Geological, Resource and Risk agents (parallel)"),
    ("Parallel agent", None, None),
    ("[STEP 3/4]", 0.60, "Step 3/4 — Exploration Decision Agent"),
    ("[STEP 4/4]", 0.70, "Step 4/4 — Recommendation and Explanation Agent"),
    ("Pipeline ", 0.80, "Stage 4 orchestration finished"),
]


def _progress_for(msg: str, current: float) -> tuple[float, Optional[str]]:
    for marker, frac, label in _PROGRESS_MARKERS:
        if marker in msg:
            if frac is None:   # each parallel agent completion
                return min(current + 0.1, 0.55), msg.split(": ", 1)[-1]
            return frac, label
    return current, None


def run_full_analysis(
    df: pd.DataFrame,
    dataset_label: str,
    save_reports: bool = True,
    scenario: str = "baseline",
    supply_effect: Optional[str] = None,
    progress_cb: Optional[Callable[[float, str], None]] = None,
    poll_s: float = 0.05,
) -> AnalysisBundle:
    """Run Stage 4 (existing orchestrator) then Stage 5 (existing DecisionEngine)."""
    if not _RUN_LOCK.acquire(blocking=False):
        raise AnalysisBusyError("An analysis run is already in progress. Please wait for it to finish.")
    cb = progress_cb or (lambda f, m: None)
    log_q: "queue.Queue[str]" = queue.Queue()
    handler = _QueueHandler(log_q)
    loggers = [logging.getLogger(n) for n in ("orchestrator", "agents", "decision_engine")]
    run_log: list[str] = []
    try:
        from engine.orchestrator import ManganeseOrchestrator, save_report
        # Capture INFO progress regardless of the host's global logging setup (pytest, Streamlit, …);
        # previous levels are restored in `finally`.
        old_levels = {lg: lg.level for lg in loggers}
        for lg in loggers:
            lg.addHandler(handler)
            lg.setLevel(logging.INFO)

        cb(0.02, "Starting Stage 4 orchestrator")
        orch = ManganeseOrchestrator(dataframe=df)
        box: dict = {}

        def _target():
            try:
                box["result"] = orch.run()
            except Exception as exc:  # orchestrator normally catches everything itself
                box["error"] = exc

        worker = threading.Thread(target=_target, name="stage4-orchestrator", daemon=True)
        worker.start()
        progress = 0.02
        while True:
            alive = worker.is_alive()
            while not log_q.empty():
                msg = log_q.get_nowait()
                run_log.append(msg)
                progress, label = _progress_for(msg, progress)
                if label:
                    cb(progress, label)
            if not alive:
                break
            worker.join(poll_s)

        if "error" in box:
            return AnalysisBundle(None, None, df, dataset_label, "live run",
                                  run_log=run_log, errors=[f"Orchestrator error: {box['error']}"])
        result = box["result"]
        bundle = AnalysisBundle(result, None, df, dataset_label, "live run", run_log=run_log)

        if save_reports:
            bundle.stage4_report_path = str(save_report(result, result["run_id"]))

        if not bundle.stage4_ok:
            bundle.errors.append(f"Stage 4 status {result.get('status')}: {result.get('error')}")
            cb(1.0, "Stage 4 failed — Decision Engine not run")
            return bundle

        cb(0.85, "Stage 5 — Decision Engine scoring")
        try:
            overrides = {"supply_shortage_effect": supply_effect} if supply_effect else {}
            engine = DecisionEngine(result, config=get_config(scenario, **overrides), dataframe=df)
            bundle.decision_report = engine.run()
            if save_reports:
                paths = DecisionEngine.save_report(bundle.decision_report)
                bundle.decision_report_paths = {k: str(v) for k, v in paths.items()}
        except (DecisionInputError, ValueError) as exc:
            bundle.errors.append(f"Decision Engine error: {exc}")
        while not log_q.empty():
            run_log.append(log_q.get_nowait())
        cb(1.0, "Analysis complete")
        return bundle
    finally:
        for lg in loggers:
            lg.removeHandler(handler)
            if "old_levels" in locals():
                lg.setLevel(old_levels[lg])
        _RUN_LOCK.release()


def rerun_decision_engine(bundle: AnalysisBundle, scenario: str = "baseline",
                          supply_effect: Optional[str] = None) -> dict:
    """Re-score an existing Stage 4 result with another scenario (not saved)."""
    if not bundle.stage4_ok:
        raise DecisionInputError("No successful Stage 4 result available.")
    overrides = {"supply_shortage_effect": supply_effect} if supply_effect else {}
    engine = DecisionEngine(bundle.pipeline_result, config=get_config(scenario, **overrides),
                            dataframe=bundle.dataset)
    return engine.run()


# ---------------------------------------------------------------------------
# Saved reports
# ---------------------------------------------------------------------------
def list_stage4_reports(reports_dir: pathlib.Path = REPORTS_DIR, include_tests: bool = False) -> list[pathlib.Path]:
    reports_dir = pathlib.Path(reports_dir)
    if not reports_dir.exists():
        return []
    files = [p for p in reports_dir.glob("orchestration_report_*.json")
             if include_tests or not p.stem.startswith("orchestration_report_TEST")]
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


def list_decision_reports(decision_dir: pathlib.Path = DECISION_DIR) -> list[pathlib.Path]:
    decision_dir = pathlib.Path(decision_dir)
    if not decision_dir.exists():
        return []
    return sorted(decision_dir.glob("decision_report_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)


def _read_json(path: pathlib.Path) -> Optional[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def load_saved_analysis(
    reports_dir: pathlib.Path = REPORTS_DIR,
    decision_dir: pathlib.Path = DECISION_DIR,
    dataset_path: pathlib.Path = DEFAULT_DATASET,
    stage4_path: Optional[pathlib.Path] = None,
) -> Optional[AnalysisBundle]:
    """
    Load the most recent usable Stage 4 report (non-test) and its matching
    Stage 5 decision report. If no matching decision report exists, the
    existing DecisionEngine is run on the saved Stage 4 result (not saved).
    Returns None when no usable Stage 4 report exists.
    """
    candidates = [pathlib.Path(stage4_path)] if stage4_path else list_stage4_reports(reports_dir)
    dataset_path = pathlib.Path(dataset_path)
    if not dataset_path.exists():
        return None
    df = pd.read_csv(dataset_path)
    errors: list[str] = []
    for path in candidates:
        result = _read_json(path)
        if not result:
            errors.append(f"{path.name}: unreadable JSON")
            continue
        if result.get("status") not in ("SUCCESS", "PARTIAL"):
            errors.append(f"{path.name}: Stage 4 status {result.get('status')}")
            continue
        run_id = result.get("run_id")
        bundle = AnalysisBundle(result, None, df, "SIMULATED (default dataset)", "saved reports",
                                stage4_report_path=str(path), errors=list(errors))
        for dpath in list_decision_reports(decision_dir):
            rep = _read_json(dpath)
            if (rep and rep.get("report_metadata", {}).get("stage4_run_id") == run_id
                    and rep.get("configuration", {}).get("scenario_name") == "baseline"):
                bundle.decision_report = rep
                bundle.decision_report_paths = {"json": str(dpath)}
                break
        if bundle.decision_report is None:
            try:
                bundle.decision_report = DecisionEngine(result, dataframe=df).run()
                bundle.decision_report_paths = {}
            except (DecisionInputError, ValueError) as exc:
                bundle.errors.append(f"{path.name}: Decision Engine could not use this report ({exc})")
                continue
        return bundle
    return None
