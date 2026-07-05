"""Ripple CLI entrypoint.

Layer 1 (static graph analysis) lives in `diff.py` / `pygraph.py` /
`analyze.py`. See CLAUDE.md at the repo root for architecture and build order.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import click

from ripple.analyze import run_analysis
from ripple.errors import RippleError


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


@main.command()
def history():
    """Show local test run history (Layer 3 - flaky detection). Not implemented yet."""
    click.echo("[ripple] history -- not implemented yet (see CLAUDE.md, Layer 3)")


if __name__ == "__main__":
    main()
