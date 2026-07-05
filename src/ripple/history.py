"""Layer 3: local SQLite test-run history + flip-flop flaky detection.

No server, no external dependency -- sqlite3 is stdlib. This module only
knows how to store and query "what happened when we ran test X"; the
run-time policy (who gets rerun, what gates a PR) lives in `testrun.py`.

Known limitation: this file is local to wherever it's written. On an
ephemeral CI runner that's a fresh disk every job, so persistence across CI
runs is a Layer 4 (GitHub Action) concern -- e.g. wrapping this path with
`actions/cache` -- not something this module tries to solve.
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id TEXT NOT NULL,
    outcome TEXT NOT NULL,
    duration REAL NOT NULL,
    git_sha TEXT NOT NULL,
    timestamp REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_test_id ON runs(test_id, timestamp);
"""


@dataclass(frozen=True)
class TestSummary:
    test_id: str
    total_runs: int
    pass_count: int
    fail_count: int
    is_flaky: bool
    last_outcome: str
    last_git_sha: str


class HistoryStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> HistoryStore:
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def record(
        self,
        test_id: str,
        outcome: str,
        duration: float,
        git_sha: str,
        timestamp: float | None = None,
    ) -> None:
        self._conn.execute(
            "INSERT INTO runs (test_id, outcome, duration, git_sha, timestamp) "
            "VALUES (?, ?, ?, ?, ?)",
            (test_id, outcome, duration, git_sha, timestamp if timestamp is not None else time.time()),
        )
        self._conn.commit()

    def recent_outcomes(self, test_id: str, limit: int) -> list[str]:
        rows = self._conn.execute(
            "SELECT outcome FROM runs WHERE test_id = ? ORDER BY timestamp DESC, id DESC LIMIT ?",
            (test_id, limit),
        ).fetchall()
        return [r[0] for r in rows]

    def has_history(self, test_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM runs WHERE test_id = ? LIMIT 1", (test_id,)
        ).fetchone()
        return row is not None

    def is_flaky(self, test_id: str, lookback: int = 10) -> bool:
        """A test is flaky if its recent outcomes contain both a pass and a
        fail -- it flipped, regardless of what changed (or didn't) between
        runs. Simple and boring on purpose."""
        outcomes = set(self.recent_outcomes(test_id, lookback))
        return "passed" in outcomes and "failed" in outcomes

    def all_test_ids(self) -> list[str]:
        rows = self._conn.execute("SELECT DISTINCT test_id FROM runs").fetchall()
        return [r[0] for r in rows]

    def summary(self, lookback: int = 10) -> list[TestSummary]:
        summaries = []
        for test_id in sorted(self.all_test_ids()):
            rows = self._conn.execute(
                "SELECT outcome, git_sha FROM runs WHERE test_id = ? "
                "ORDER BY timestamp DESC, id DESC",
                (test_id,),
            ).fetchall()
            outcomes = [r[0] for r in rows]
            recent = set(outcomes[:lookback])
            summaries.append(
                TestSummary(
                    test_id=test_id,
                    total_runs=len(rows),
                    pass_count=sum(1 for o in outcomes if o == "passed"),
                    fail_count=sum(1 for o in outcomes if o == "failed"),
                    is_flaky="passed" in recent and "failed" in recent,
                    last_outcome=rows[0][0],
                    last_git_sha=rows[0][1],
                )
            )
        return summaries
