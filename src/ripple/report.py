"""Layer 4: turn a RunReport (and the AnalysisResult it carries, if any)
into a human-readable PR comment.

Pure formatting, no GitHub API calls -- easy to test, and easy to pipe into
`gh pr comment --body-file`. This is what makes it safe to trust a tool that
skips tests: every skip, rerun, and deferral decision gets spelled out here,
never silently.
"""
from __future__ import annotations

from ripple.testrun import RunReport

MARKER = "<!-- ripple-report -->"


def build_comment(run: RunReport) -> str:
    analysis = run.analysis
    lines: list[str] = [MARKER, "## Ripple test report", ""]

    if run.selection_mode == "no-impact":
        lines.append("No changed file affects any test. **0 tests ran.**")
        if analysis and analysis.changed_files:
            lines.append("")
            lines.append(f"Changed files checked ({len(analysis.changed_files)}):")
            for f in analysis.changed_files:
                lines.append(f"- `{f}`")
        return "\n".join(lines)

    if run.selection_mode == "full-unexplained-fallback" and analysis:
        lines.append(
            f"Ran the full suite: {len(analysis.unexplained_changes)} changed file(s) "
            "aren't explained by static import analysis, and there's no semantic "
            "fallback configured yet, so Ripple can't safely narrow the test set."
        )
        lines.append("")
        lines.append("Unexplained changes:")
        for f in analysis.unexplained_changes:
            lines.append(f"- `{f}`")
        lines.append("")

    lines.append(
        f"**Ran {len(run.ran)}** -- {len(run.passed)} passed, {len(run.failed)} failed, "
        f"{len(run.skipped)} skipped."
    )

    if analysis and run.selection_mode == "impacted" and analysis.skipped_tests:
        lines.append("")
        lines.append(f"Skipped as not impacted ({len(analysis.skipped_tests)}):")
        for t in analysis.skipped_tests:
            lines.append(f"- `{t}`")

    if run.failed:
        lines.append("")
        lines.append(f"### Failed ({len(run.failed)})")
        for t in run.failed:
            lines.append(f"- `{t}`")

    if run.flaky:
        lines.append("")
        lines.append(f"### Flaky -- reran, not blocking ({len(run.flaky)})")
        for t, reason in run.flaky:
            lines.append(f"- `{t}` ({reason})")

    if run.deferred:
        lines.append("")
        lines.append(f"### Deferred to nightly -- expensive + low risk ({len(run.deferred)})")
        for t in run.deferred:
            lines.append(f"- `{t}`")

    lines.append("")
    lines.append(f"**Status: {'FAIL' if run.failed else 'PASS'}**")

    return "\n".join(lines)
