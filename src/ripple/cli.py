"""Ripple CLI entrypoint.

Layer 1 (static graph analysis) is the first thing to implement here.
See CLAUDE.md at the repo root for architecture and build order.
"""
import click


@click.group()
def main():
    """Ripple: LLM-augmented test impact analysis with flaky-aware CI scheduling."""
    pass


@main.command()
@click.option("--base", default="main", help="Base branch/commit to diff against.")
def analyze(base: str):
    """Analyze changes against BASE and report which tests are impacted.

    TODO (Layer 1):
      1. git diff --name-only {base}...HEAD to get changed files
      2. build a module import graph for the repo (start with Python's ast module)
      3. map changed files -> directly + transitively impacted test files
      4. print the resulting test subset (and total vs. skipped count)
    """
    click.echo(f"[ripple] analyze against base='{base}' -- not implemented yet")
    click.echo("See CLAUDE.md, Layer 1, for what to build first.")


@main.command()
def history():
    """Show local test run history (Layer 3 - flaky detection). Not implemented yet."""
    click.echo("[ripple] history -- not implemented yet (see CLAUDE.md, Layer 3)")


if __name__ == "__main__":
    main()
