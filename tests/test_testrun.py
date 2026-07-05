from ripple.history import HistoryStore
from ripple.testrun import classify, execute, run_pytest


def test_classify_all_passed():
    assert classify(["passed", "passed"]) == "passed"


def test_classify_all_failed():
    assert classify(["failed", "failed"]) == "failed"


def test_classify_mixed_is_flaky():
    assert classify(["passed", "failed", "passed"]) == "flaky"


def test_classify_all_skipped():
    assert classify(["skipped", "skipped"]) == "skipped"


def test_classify_passed_and_skipped_is_passed():
    assert classify(["passed", "skipped"]) == "passed"


def test_run_pytest_records_pass_and_fail(pytester):
    pytester.makepyfile(
        test_sample="""
        def test_ok():
            assert True

        def test_bad():
            assert False
        """
    )
    results = run_pytest([str(pytester.path)])
    outcomes = {nodeid.split("::")[-1]: r.outcome for nodeid, r in results.items()}
    assert outcomes["test_ok"] == "passed"
    assert outcomes["test_bad"] == "failed"


def test_execute_reruns_and_flags_flaky_new_test(pytester, tmp_path):
    counter_file = tmp_path / "counter.txt"
    counter_file.write_text("0")
    pytester.makepyfile(
        test_flaky=f"""
        from pathlib import Path

        def test_flip():
            p = Path(r"{counter_file}")
            n = int(p.read_text())
            p.write_text(str(n + 1))
            assert n % 2 == 0
        """
    )
    with HistoryStore(tmp_path / "h.db") as history:
        report = execute(
            repo_root=pytester.path,
            pytest_args=[str(pytester.path)],
            history=history,
            git_sha="deadbeef",
            rerun_count=3,
        )

    assert any(t.endswith("test_flip") for t, _ in report.flaky)
    assert any(reason == "new test" for _, reason in report.flaky)
    assert report.failed == []
    assert report.rerun_counts


def test_execute_new_test_consistently_failing_blocks(pytester, tmp_path):
    pytester.makepyfile(
        test_broken="""
        def test_broken():
            assert False
        """
    )
    with HistoryStore(tmp_path / "h.db") as history:
        report = execute(
            repo_root=pytester.path,
            pytest_args=[str(pytester.path)],
            history=history,
            git_sha="sha1",
            rerun_count=2,
        )

    assert any(t.endswith("test_broken") for t in report.failed)
    assert report.flaky == []


def test_execute_skips_rerun_once_test_is_known_stable(pytester, tmp_path):
    pytester.makepyfile(
        test_stable="""
        def test_ok():
            assert True
        """
    )
    with HistoryStore(tmp_path / "h.db") as history:
        first = execute(
            repo_root=pytester.path,
            pytest_args=[str(pytester.path)],
            history=history,
            git_sha="sha1",
            rerun_count=2,
        )
        assert first.rerun_counts  # brand new -> verified with reruns

        second = execute(
            repo_root=pytester.path,
            pytest_args=[str(pytester.path)],
            history=history,
            git_sha="sha2",
            rerun_count=2,
        )
        assert second.rerun_counts == {}  # now known-stable, no rerun needed
        assert second.passed
