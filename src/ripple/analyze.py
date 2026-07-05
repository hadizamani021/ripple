"""Layer 1 orchestration: combine `diff` + `pygraph` into one report.

This is deliberately the only "static graph can't explain this" bookkeeping
Layer 1 does. It doesn't try to explain `unexplained_changes` itself -- that
list is exactly the input Layer 2 (LLM semantic fallback) will consume later.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ripple.diff import get_changed_files
from ripple.pygraph import build_dependency_graph, find_impacted, is_test_file


@dataclass
class TestImpact:
    __test__ = False  # not a pytest test class despite the name

    test_file: str
    changed_file: str
    chain: list[str]


@dataclass
class AnalysisResult:
    base: str
    changed_files: list[str]
    unexplained_changes: list[str]
    all_tests: list[str]
    impacted_tests: list[TestImpact] = field(default_factory=list)
    skipped_tests: list[str] = field(default_factory=list)


def run_analysis(repo_root: Path, base: str) -> AnalysisResult:
    repo_root = repo_root.resolve()
    changed = get_changed_files(repo_root, base)
    changed_paths = [repo_root / c for c in changed]

    graph, _index = build_dependency_graph(repo_root)
    known_files = set(graph.keys())

    changed_py = [p for p in changed_paths if p in known_files]
    unexplained = sorted(
        c for c, p in zip(changed, changed_paths) if p not in known_files
    )

    impacted_map = find_impacted(graph, set(changed_py))

    all_tests = sorted(
        str(p.relative_to(repo_root)) for p in known_files if is_test_file(p)
    )

    impacted_tests = []
    for f, chain in impacted_map.items():
        if is_test_file(f):
            impacted_tests.append(
                TestImpact(
                    test_file=str(f.relative_to(repo_root)),
                    changed_file=str(chain[0].relative_to(repo_root)),
                    chain=[str(x.relative_to(repo_root)) for x in chain],
                )
            )
    impacted_tests.sort(key=lambda t: t.test_file)

    impacted_names = {t.test_file for t in impacted_tests}
    skipped_tests = sorted(t for t in all_tests if t not in impacted_names)

    return AnalysisResult(
        base=base,
        changed_files=changed,
        unexplained_changes=unexplained,
        all_tests=all_tests,
        impacted_tests=impacted_tests,
        skipped_tests=skipped_tests,
    )
