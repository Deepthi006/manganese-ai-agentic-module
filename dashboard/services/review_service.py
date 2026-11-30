"""
dashboard/services/review_service.py
=====================================
Persistent human review decisions (SQLite, standard library only).

Rules
-----
- Every target starts as PENDING_HUMAN_REVIEW. Nothing is recorded until a
  reviewer explicitly submits a decision.
- Decisions are append-only (full history); the latest entry per location is
  its current status.
- drilling_authorised is ALWAYS stored as 0. The table enforces this with a
  CHECK constraint. An APPROVE decision means "approved for further
  investigation planning" only. No separate authorised geological approval
  workflow exists in this system, so drilling can never be authorised here.
"""

from __future__ import annotations

import os
import pathlib
import sqlite3
from datetime import datetime, timezone
from typing import Iterable, Optional

import pandas as pd

from dashboard.services import BASE_DIR

PENDING = "PENDING_HUMAN_REVIEW"
APPROVE = "APPROVE"
NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"
REJECT = "REJECT"
REVIEW_OPTIONS = (PENDING, APPROVE, NEEDS_MORE_EVIDENCE, REJECT)
COMMENT_REQUIRED = (NEEDS_MORE_EVIDENCE, REJECT)

DECISION_MEANING = {
    PENDING: "Not yet reviewed (or reset to pending by a reviewer).",
    APPROVE: "Approved for further investigation PLANNING only — this is NOT drilling authorisation.",
    NEEDS_MORE_EVIDENCE: "Reviewer requires additional field or data evidence before any decision.",
    REJECT: "Reviewer rejects the target for further investigation at this time.",
}

DEFAULT_DB = BASE_DIR / "outputs" / "human_review" / "review_decisions.db"
DB_ENV_VAR = "MANGANESE_REVIEW_DB"

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS review_decisions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    location_id         TEXT NOT NULL,
    decision            TEXT NOT NULL CHECK (decision IN {REVIEW_OPTIONS}),
    reviewer            TEXT NOT NULL,
    comment             TEXT,
    stage4_run_id       TEXT,
    strategic_priority_score REAL,
    final_tier          TEXT,
    drilling_authorised INTEGER NOT NULL DEFAULT 0 CHECK (drilling_authorised = 0),
    recorded_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_review_location ON review_decisions(location_id);
"""


class ReviewError(ValueError):
    """Invalid review submission."""


def default_db_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get(DB_ENV_VAR, DEFAULT_DB))


class ReviewStore:
    def __init__(self, path: Optional[str | pathlib.Path] = None):
        self.path = pathlib.Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    # ------------------------------------------------------------------
    def record(
        self,
        location_id: str,
        decision: str,
        reviewer: str,
        comment: str = "",
        stage4_run_id: Optional[str] = None,
        strategic_priority_score: Optional[float] = None,
        final_tier: Optional[str] = None,
    ) -> dict:
        """Record one explicit reviewer decision. drilling_authorised is always False."""
        location_id = (location_id or "").strip()
        reviewer = (reviewer or "").strip()
        comment = (comment or "").strip()
        if not location_id:
            raise ReviewError("location_id is required.")
        if decision not in REVIEW_OPTIONS:
            raise ReviewError(f"decision must be one of {REVIEW_OPTIONS}.")
        if not reviewer:
            raise ReviewError("Reviewer name is required to record a decision.")
        if decision in COMMENT_REQUIRED and not comment:
            raise ReviewError(f"A comment explaining the evidence is required for {decision}.")
        row = {
            "location_id": location_id, "decision": decision, "reviewer": reviewer,
            "comment": comment, "stage4_run_id": stage4_run_id,
            "strategic_priority_score": strategic_priority_score, "final_tier": final_tier,
            "drilling_authorised": 0,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        with self._connect() as con:
            cur = con.execute(
                f"INSERT INTO review_decisions ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                tuple(row.values()),
            )
            row["id"] = cur.lastrowid
        row["drilling_authorised"] = False
        return row

    def history(self, location_id: Optional[str] = None) -> pd.DataFrame:
        sql = "SELECT * FROM review_decisions"
        params: tuple = ()
        if location_id:
            sql += " WHERE location_id = ?"
            params = (location_id,)
        sql += " ORDER BY id DESC"
        with self._connect() as con:
            df = pd.read_sql_query(sql, con, params=params)
        df["drilling_authorised"] = df["drilling_authorised"].astype(bool)
        return df

    def latest(self) -> pd.DataFrame:
        """Current (latest) decision per location."""
        sql = """
            SELECT r.* FROM review_decisions r
            JOIN (SELECT location_id, MAX(id) AS max_id FROM review_decisions GROUP BY location_id) m
              ON r.id = m.max_id
            ORDER BY r.location_id
        """
        with self._connect() as con:
            df = pd.read_sql_query(sql, con)
        df["drilling_authorised"] = df["drilling_authorised"].astype(bool)
        return df

    def status_for(self, location_ids: Iterable[str]) -> dict:
        latest = self.latest().set_index("location_id")["decision"].to_dict()
        return {lid: latest.get(lid, PENDING) for lid in location_ids}

    def summary(self, location_ids: Iterable[str]) -> dict:
        counts = {opt: 0 for opt in REVIEW_OPTIONS}
        for decision in self.status_for(location_ids).values():
            counts[decision] += 1
        return counts
