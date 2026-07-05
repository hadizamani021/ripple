"""Ripple CLI entrypoint.

Layer 1 (static graph analysis) lives in `diff.py` / `pygraph.py` /
`analyze.py`. Layer 3 (flaky-aware scheduling) lives in `history.py` /
`testrun.py`.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import click

from ripple.analyze import run_analysis
from ripple.diff import get_head_sha
from ripple.errors import RippleError
from ripple.history import HistoryStore
from ripple.report import build_comment
from ripple.testrun import execute


@click.group()
def main():
    """Ripple: LLM-augmented test impact analysis with flaky-aware CI scheduling."""
    pass


@main.command()
@click.option("--base", default="main", help="Base branch/commit to diff against.")
@click.option(
    "--repo",
    default=".",
    type=click.Path(exists=True, file_okay=False),
    help="Path to the repo to analyze (default: current directory).",
)
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON.")
@click.option(
    "--verbose", is_flag=True, help="Show the full import chain for each impacted test."
)
def analyze(base: str, repo: str, as_json: bool, verbose: bool):
    """Analyze changes against BASE and report which tests are impacted."""
    repo_root = Path(repo).resolve()
    try:
        result = run_analysis(repo_root, base)
    except RippleError as e:
        click.echo(f"[ripple] error: {e}", err=True)
        raise SystemExit(1)

    if as_json:
        click.echo(json.dumps(asdict(result), indent=2))
        return

    click.echo(f"[ripple] analyze  base={base}  repo={repo_root}")
    click.echo()

    click.echo(f"Changed files ({len(result.changed_files)}):")
    if result.changed_files:
        for f in result.changed_files:
            click.echo(f"  - {f}")
    else:
        click.echo("  (none)")
    click.echo()

    total = len(result.all_tests)
    n_impacted = len(result.impacted_tests)
    n_skipped = len(result.skipped_tests)
    click.echo(f"Impacted tests ({n_impacted} of {total} total -- {n_skipped} skipped):")
    if result.impacted_tests:
        for t in result.impacted_tests:
            if verbose:
                click.echo(f"  - {' -> '.join(t.chain)}")
            else:
                click.echo(f"  - {t.test_file}  (via {t.changed_file})")
    else:
        click.echo("  (none)")
    click.echo()

    if result.unexplained_changes:
        click.echo(
            "Unexplained changes (static graph can't trace these -- "
            "candidates for the Layer 2 LLM fallback):"
        )
        for f in result.unexplained_changes:
            click.echo(f"  - {f}")
        click.echo()

    if result.skipped_tests:
        click.echo(f"Skipped tests ({n_skipped}):")
        for t in result.skipped_tests:
            click.echo(f"  - {t}")


def _default_history_path(repo_root: Path, history_path: str | None) -> Path:
    return Path(history_path) if history_path else repo_root / ".ripple" / "history.db"


@main.command(context_settings={"ignore_unknown_options": True})
@click.argument("pytest_args", nargs=-1, type=click.UNPROCESSED)
@click.option(
    "--repo",
    default=".",
    type=click.Path(exists=True, file_okay=False),
    help="Path to the repo to run tests in (default: current directory).",
)
@click.option("--history", "history_path", default=None, help="Path to the history DB (default: <repo>/.ripple/history.db).")
@click.option("--rerun-count", default=3, show_default=True, help="Times to rerun new/recently-flaky tests before trusting the result.")
@click.option("--flaky-lookback", default=10, show_default=True, help="How many recent runs to check for a pass/fail flip.")
@click.option("--expensive", "expensive_specs", multiple=True, help="Nodeid or file/dir path to treat as expensive (repeatable).")
@click.option("--defer-expensive/--no-defer-expensive", default=False, help="Skip expensive tests when the change looks low-risk (see --base).")
@click.option("--include-expensive", is_flag=True, help="Force-run expensive tests even if they'd be deferred (use for nightly runs).")
@click.option("--base", default="main", help="Base branch for the risk check used by --defer-expensive.")
@click.option("--low-risk-max-impacted", default=5, show_default=True, help="Max impacted tests (per `ripple analyze`) still considered low risk.")
@click.option("--impacted", "use_impacted", is_flag=True, help="Only run tests `ripple analyze` says are impacted (falls back to a full run if some changes are unexplained).")
@click.option("--comment-file", "comment_file", default=None, type=click.Path(dir_okay=False), help="Write a markdown PR-comment report to this path.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON.")
def run(
    pytest_args: tuple[str, ...],
    repo: str,
    history_path: str | None,
    rerun_count: int,
    flaky_lookback: int,
    expensive_specs: tuple[str, ...],
    defer_expensive: bool,
    include_expensive: bool,
    base: str,
    low_risk_max_impacted: int,
    use_impacted: bool,
    comment_file: str | None,
    as_json: bool,
):
    """Run tests, recording history and auto-rerunning new/flaky tests before trusting them to gate."""
    repo_root = Path(repo).resolve()
    db_path = _default_history_path(repo_root, history_path)

    try:
        git_sha = get_head_sha(repo_root)
    except RippleError as e:
        click.echo(f"[ripple] error: {e}", err=True)
        raise SystemExit(1)

    with HistoryStore(db_path) as history_store:
        report = execute(
            repo_root=repo_root,
            pytest_args=list(pytest_args),
            history=history_store,
            git_sha=git_sha,
            rerun_count=rerun_count,
            flaky_lookback=flaky_lookback,
            expensive_specs=list(expensive_specs),
            defer_expensive=defer_expensive,
            base=base,
            low_risk_max_impacted=low_risk_max_impacted,
            include_expensive=include_expensive,
            use_impacted=use_impacted,
        )

    if comment_file:
        Path(comment_file).write_text(build_comment(report))

    if as_json:
        click.echo(json.dumps(asdict(report), indent=2))
        raise SystemExit(1 if report.failed else 0)

    click.echo()
    click.echo(f"[ripple] run  history={db_path}  selection={report.selection_mode}")

    if report.selection_mode == "no-impact":
        click.echo("No changed file affects any test -- 0 tests ran.")
        raise SystemExit(0)

    if report.selection_mode == "full-unexplained-fallback" and report.analysis:
        click.echo(
            f"{len(report.analysis.unexplained_changes)} changed file(s) aren't explained "
            "by static analysis -- ran the full suite instead of risking an under-selection:"
        )
        for f in report.analysis.unexplained_changes:
            click.echo(f"  - {f}")
        click.echo()

    click.echo(f"Ran {len(report.ran)} tests -- {len(report.passed)} passed, "
               f"{len(report.failed)} failed, {len(report.skipped)} skipped.")

    if report.selection_mode == "impacted" and report.analysis and report.analysis.skipped_tests:
        click.echo(f"\nSkipped as not impacted ({len(report.analysis.skipped_tests)}):")
        for t in report.analysis.skipped_tests:
            click.echo(f"  - {t}")

    if report.failed:
        click.echo(f"\nFailed ({len(report.failed)}):")
        for t in report.failed:
            click.echo(f"  - {t}")

    if report.flaky:
        click.echo(f"\nFlaky -- reran up to {rerun_count}x, not blocking the build ({len(report.flaky)}):")
        for t, reason in report.flaky:
            click.echo(f"  - {t}  ({reason})")

    if report.deferred:
        click.echo(f"\nDeferred to nightly -- expensive + low-risk change ({len(report.deferred)}):")
        for t in report.deferred:
            click.echo(f"  - {t}")

    raise SystemExit(1 if report.failed else 0)


@main.command()
@click.option(
    "--repo",
    default=".",
    type=click.Path(exists=True, file_okay=False),
    help="Path to the repo (default: current directory).",
)
@click.option("--history", "history_path", default=None, help="Path to the history DB (default: <repo>/.ripple/history.db).")
@click.option("--flaky-lookback", default=10, show_default=True, help="How many recent runs to check for a pass/fail flip.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON.")
def history(repo: str, history_path: str | None, flaky_lookback: int, as_json: bool):
    """Show local test run history and flag flaky tests (Layer 3)."""
    repo_root = Path(repo).resolve()
    db_path = _default_history_path(repo_root, history_path)

    if not db_path.exists():
        click.echo(f"[ripple] no history yet at {db_path} -- run `ripple run` first.")
        return

    with HistoryStore(db_path) as history_store:
        summaries = history_store.summary(lookback=flaky_lookback)

    if as_json:
        click.echo(json.dumps([asdict(s) for s in summaries], indent=2))
        return

    if not summaries:
        click.echo("[ripple] no test runs recorded yet.")
        return

    click.echo(f"[ripple] history  {db_path}  ({len(summaries)} tests tracked)")

    flaky = [s for s in summaries if s.is_flaky]
    if flaky:
        click.echo(f"\nFlaky ({len(flaky)}):")
        for s in flaky:
            click.echo(
                f"  - {s.test_id}  ({s.pass_count}p/{s.fail_count}f of {s.total_runs} runs, "
                f"last={s.last_outcome})"
            )

    stable = [s for s in summaries if not s.is_flaky]
    if stable:
        click.echo(f"\nStable ({len(stable)}):")
        for s in stable:
            click.echo(f"  - {s.test_id}  ({s.total_runs} runs, last={s.last_outcome})")


if __name__ == "__main__":
    main()
