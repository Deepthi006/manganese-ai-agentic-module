"""
agents/base_agent.py
=====================
Abstract base class shared by all six specialist agents.

Every agent:
  - Has a unique name and version.
  - Receives a standard dict input.
  - Returns a standard AgentResult dict.
  - Records its own execution status and timing.
  - Raises AgentError on critical failure.
"""

import logging
import traceback
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger(__name__)


class AgentError(Exception):
    """Raised when an agent encounters an unrecoverable error."""
    pass


class ValidationError(AgentError):
    """Raised by the Data Validation Agent on critical schema failures."""
    pass


@dataclass
class AgentResult:
    """
    Standard return type for every agent.

    Fields
    ------
    agent_name   : str   — name of the agent that produced this result
    status       : str   — "SUCCESS" | "PARTIAL" | "FAILED" | "SKIPPED"
    outputs      : dict  — structured domain-specific results
    errors       : list  — list of error message strings (empty if SUCCESS)
    warnings     : list  — non-fatal issues found during processing
    timestamp    : str   — ISO-8601 UTC timestamp when result was produced
    duration_s   : float — wall-clock seconds the agent took to run
    input_summary: dict  — lightweight summary of inputs received
    """
    agent_name:    str
    status:        str                    = "SUCCESS"
    outputs:       dict                   = field(default_factory=dict)
    errors:        list                   = field(default_factory=list)
    warnings:      list                   = field(default_factory=list)
    timestamp:     str                    = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    duration_s:    float                  = 0.0
    input_summary: dict                   = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    def is_ok(self) -> bool:
        return self.status in ("SUCCESS", "PARTIAL")


class BaseAgent(ABC):
    """
    Abstract base for all specialist agents.

    Subclasses must implement _run(inputs: dict) -> dict,
    which returns the agent-specific outputs dict.
    The base class handles timing, error catching, and result packaging.
    """

    VERSION = "1.0.0"

    def __init__(self, name: str, critical: bool = False):
        """
        Parameters
        ----------
        name     : str  — unique agent name
        critical : bool — if True, an AgentError stops the entire pipeline
        """
        self.name     = name
        self.critical = critical
        self.logger   = logging.getLogger(f"agents.{name.replace(' ', '_').lower()}")

    @abstractmethod
    def _run(self, inputs: dict) -> dict:
        """
        Core agent logic. Receives the shared input dict, returns
        a domain-specific outputs dict. Raise AgentError on failure.
        """

    def run(self, inputs: dict) -> AgentResult:
        """
        Public entry point called by the orchestrator.

        Wraps _run() with timing, exception handling, and result packaging.
        """
        import time
        self.logger.info("Agent '%s' starting.", self.name)
        t0 = time.perf_counter()

        result = AgentResult(
            agent_name=self.name,
            input_summary=self._make_input_summary(inputs),
        )

        try:
            outputs = self._dispatch(inputs)
            # Optional, additive status contract (used by REAL_BHARVELI mode): an agent may report
            # PARTIAL honestly (e.g. evidence unavailable) instead of a blanket SUCCESS.
            status = outputs.pop("agent_status", "SUCCESS") if isinstance(outputs, dict) else "SUCCESS"
            result.warnings   = list(outputs.pop("agent_warnings", [])) if isinstance(outputs, dict) else []
            result.outputs    = outputs
            result.status     = status if status in ("SUCCESS", "PARTIAL") else "SUCCESS"
            result.duration_s = round(time.perf_counter() - t0, 4)
            self.logger.info("Agent '%s' completed in %.3fs.", self.name, result.duration_s)

        except (AgentError, ValidationError) as exc:
            result.status     = "FAILED"
            result.errors     = [str(exc)]
            result.duration_s = round(time.perf_counter() - t0, 4)
            self.logger.error("Agent '%s' FAILED: %s", self.name, exc)
            if self.critical:
                raise  # Propagate so orchestrator can halt the pipeline

        except Exception as exc:
            tb = traceback.format_exc()
            result.status     = "FAILED"
            result.errors     = [f"Unexpected error in {self.name}: {exc}", tb]
            result.duration_s = round(time.perf_counter() - t0, 4)
            self.logger.error("Agent '%s' unexpected error: %s", self.name, exc, exc_info=True)
            if self.critical:
                raise AgentError(f"Critical agent '{self.name}' failed: {exc}") from exc

        return result

    def _dispatch(self, inputs: dict) -> dict:
        """
        Route to the code path for the input's data mode.
        SIMULATED / SYNTHETIC (or no data_mode key): the original `_run()` — unchanged.
        REAL_BHARVELI: the additive `_run_real()`; agents without it fail explicitly.
        """
        from agents.modes import REAL_BHARVELI, get_mode
        try:
            mode = get_mode(inputs)
        except ValueError as exc:
            raise AgentError(str(exc)) from exc
        if mode == REAL_BHARVELI:
            run_real = getattr(self, "_run_real", None)
            if run_real is None:
                raise AgentError(f"{self.name} does not support the REAL_BHARVELI mode.")
            return run_real(inputs)
        return self._run(inputs)

    def _make_input_summary(self, inputs: dict) -> dict:
        """Create a lightweight summary of inputs for the audit log."""
        summary = {}
        if "data_mode" in inputs:
            summary["data_mode"] = inputs["data_mode"]
        if "real_targets" in inputs:
            summary["real_targets"] = len(inputs["real_targets"])
            summary["source_sha256"] = (inputs.get("provenance") or {}).get("source_sha256", "")[:16]
        if "dataframe" in inputs:
            df = inputs["dataframe"]
            summary["rows"]    = len(df)
            summary["columns"] = len(df.columns)
        for key in ("dataset_path", "source", "run_id"):
            if key in inputs:
                summary[key] = inputs[key]
        return summary
