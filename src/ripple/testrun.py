"""Layer 3: run pytest, record results, and apply the new/flaky-test rerun
policy plus expensive-test deferral.

Config-driven, not automatic magic: every rerun and every deferral decision
comes back on the report so the CLI can print it. Nothing here decides
silently.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from ripple.analyze import AnalysisResult, run_analysis
from ripple.history import HistoryStore


@dataclass
class TestOutcome:
    test_id: str
    outcome: str  # "passed" | "failed" | "skipped"
    duration: float


class _ResultCollector:
    """Minimal pytest plugin: capture one outcome per test nodeid."""

    def __init__(self) -> None:
        self.results: dict[str, TestOutcome] = {}

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "call":
            self.results[report.nodeid] = TestOutcome(report.nodeid, report.outcome, report.duration)
        elif report.when in ("setup", "teardown") and report.outcome == "failed":
            # setup/teardown blew up before a "call" phase ever ran.
            self.results.setdefault(
                report.nodeid, TestOutcome(report.nodeid, "failed", report.duration)
            )


def run_pytest(pytest_args: list[str]) -> dict[str, TestOutcome]:
    collector = _ResultCollector()
    pytest.main(list(pytest_args), plugins=[collector])
    return collector.results


def classify(observations: list[str]) -> str:
    """"passed"/"failed" if every non-skipped observation agrees, "flaky" if
    this run saw both a pass and a fail, "skipped" if nothing else ran."""
    non_skipped = [o for o in observations if o != "skipped"]
    if not non_skipped:
        return "skipped"
    if "passed" in non_skipped and "failed" in non_skipped:
        return "flaky"
    return non_skipped[0]


@dataclass
class RunReport:
    ran: list[str] = field(default_factory=list)
    passed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    flaky: list[tuple[str, str]] = field(default_factory=list)  # (test_id, reason)
    deferred: list[str] = field(default_factory=list)
    rerun_counts: dict[str, int] = field(default_factory=dict)
    # "explicit" (pytest_args as given), "impacted" (narrowed to `ripple
    # analyze`'s impacted test files), "full-unexplained-fallback" (some
    # changed files aren't explained by the static graph, so ran everything
    # rather than risk under-selecting), "no-impact" (nothing changed that
    # affects any test).
    selection_mode: str = "explicit"
    analysis: AnalysisResult | None = None


def execute(
    repo_root: Path,
    pytest_args: list[str],
    history: HistoryStore,
    git_sha: str,
    rerun_count: int = 3,
    flaky_lookback: int = 10,
    expensive_specs: list[str] | None = None,
    defer_expensive: bool = False,
    base: str = "main",
    low_risk_max_impacted: int = 5,
    include_expensive: bool = False,
    use_impacted: bool = False,
) -> RunReport:
    expensive_specs = expensive_specs or []
    report = RunReport()

    needs_analysis = use_impacted or (defer_expensive and expensive_specs and not include_expensive)
    analysis: AnalysisResult | None = run_analysis(repo_root, base) if needs_analysis else None
    report.analysis = analysis

    selected_args = list(pytest_args)
    if use_impacted:
        if analysis.unexplained_changes:
            # Some changed files aren't explained by the import graph -- we
            # can't be sure nothing else is affected, so don't narrow at all.
            report.selection_mode = "full-unexplained-fallback"
        elif analysis.impacted_tests:
            report.selection_mode = "impacted"
            selected_args = sorted({t.test_file for t in analysis.impacted_tests})
        else:
            report.selection_mode = "no-impact"
            return report  # nothing changed that affects any test -- run nothing

    deferred_specs: list[str] = []
    if defer_expensive and expensive_specs and not include_expensive:
        is_low_risk = (
            not analysis.unexplained_changes
            and len(analysis.impacted_tests) <= low_risk_max_impacted
        )
        if is_low_risk:
            deferred_specs = list(expensive_specs)
    report.deferred = deferred_specs

    extra_args = list(selected_args)
    for spec in deferred_specs:
        extra_args.append(f"--deselect={spec}" if "::" in spec else f"--ignore={spec}")

    first_pass = run_pytest(extra_args)
    report.ran = sorted(first_pass.keys())

    needs_rerun: dict[str, str] = {}
    for test_id in first_pass:
        if not history.has_history(test_id):
            needs_rerun[test_id] = "new test"
        elif history.is_flaky(test_id, flaky_lookback):
            needs_rerun[test_id] = "recently flaky"

    observations: dict[str, list[str]] = {}
    for test_id, outcome in first_pass.items():
        observations[test_id] = [outcome.outcome]
        history.record(test_id, outcome.outcome, outcome.duration, git_sha)

    for test_id in needs_rerun:
        for _ in range(rerun_count):
            rerun_results = run_pytest([test_id])
            result = rerun_results.get(test_id)
            outcome = result.outcome if result else "failed"
            duration = result.duration if result else 0.0
            observations[test_id].append(outcome)
            history.record(test_id, outcome, duration, git_sha)
        report.rerun_counts[test_id] = rerun_count

    for test_id, obs in observations.items():
        status = classify(obs)
        if status == "passed":
            report.passed.append(test_id)
        elif status == "failed":
            report.failed.append(test_id)
        elif status == "flaky":
            report.flaky.append((test_id, needs_rerun.get(test_id, "flip-flopped this run")))
        else:
            report.skipped.append(test_id)

    report.passed.sort()
    report.failed.sort()
    report.skipped.sort()
    report.flaky.sort()
    return report
