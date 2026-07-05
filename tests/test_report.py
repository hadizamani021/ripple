from ripple.analyze import AnalysisResult, TestImpact
from ripple.report import MARKER, build_comment
from ripple.testrun import RunReport


def test_no_impact_report():
    analysis = AnalysisResult(
        base="main",
        changed_files=["README.md"],
        unexplained_changes=[],
        all_tests=["tests/test_a.py"],
        impacted_tests=[],
        skipped_tests=["tests/test_a.py"],
    )
    report = RunReport(selection_mode="no-impact", analysis=analysis)

    comment = build_comment(report)

    assert comment.startswith(MARKER)
    assert "0 tests ran" in comment
    assert "README.md" in comment


def test_unexplained_fallback_report():
    analysis = AnalysisResult(
        base="main",
        changed_files=["config.yaml"],
        unexplained_changes=["config.yaml"],
        all_tests=["tests/test_a.py"],
        impacted_tests=[],
        skipped_tests=[],
    )
    report = RunReport(
        selection_mode="full-unexplained-fallback",
        analysis=analysis,
        ran=["tests/test_a.py"],
        passed=["tests/test_a.py"],
    )

    comment = build_comment(report)

    assert "Ran the full suite" in comment
    assert "config.yaml" in comment
    assert "**Status: PASS**" in comment


def test_impacted_report_with_failure_and_flaky():
    analysis = AnalysisResult(
        base="main",
        changed_files=["src/a.py"],
        unexplained_changes=[],
        all_tests=["tests/test_a.py", "tests/test_b.py", "tests/test_c.py"],
        impacted_tests=[
            TestImpact(test_file="tests/test_a.py", changed_file="src/a.py", chain=["src/a.py", "tests/test_a.py"]),
            TestImpact(test_file="tests/test_b.py", changed_file="src/a.py", chain=["src/a.py", "tests/test_b.py"]),
        ],
        skipped_tests=["tests/test_c.py"],
    )
    report = RunReport(
        selection_mode="impacted",
        analysis=analysis,
        ran=["tests/test_a.py", "tests/test_b.py"],
        passed=[],
        failed=["tests/test_a.py"],
        flaky=[("tests/test_b.py", "new test")],
    )

    comment = build_comment(report)

    assert "Skipped as not impacted" in comment
    assert "tests/test_c.py" in comment
    assert "### Failed" in comment
    assert "tests/test_a.py" in comment
    assert "### Flaky" in comment
    assert "tests/test_b.py" in comment
    assert "**Status: FAIL**" in comment


def test_deferred_tests_shown():
    report = RunReport(ran=["tests/test_a.py"], passed=["tests/test_a.py"], deferred=["tests/test_slow.py"])

    comment = build_comment(report)

    assert "Deferred to nightly" in comment
    assert "tests/test_slow.py" in comment
    assert "**Status: PASS**" in comment
