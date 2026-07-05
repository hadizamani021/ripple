from ripple.history import HistoryStore


def test_record_and_recent_outcomes(tmp_path):
    with HistoryStore(tmp_path / "h.db") as store:
        store.record("tests/test_a.py::test_x", "passed", 0.1, "sha1")
        store.record("tests/test_a.py::test_x", "failed", 0.1, "sha2")
        assert store.recent_outcomes("tests/test_a.py::test_x", 10) == ["failed", "passed"]


def test_has_history(tmp_path):
    with HistoryStore(tmp_path / "h.db") as store:
        assert not store.has_history("tests/test_a.py::test_x")
        store.record("tests/test_a.py::test_x", "passed", 0.1, "sha1")
        assert store.has_history("tests/test_a.py::test_x")


def test_is_flaky_true_on_flip(tmp_path):
    with HistoryStore(tmp_path / "h.db") as store:
        store.record("t", "passed", 0.1, "sha1")
        store.record("t", "failed", 0.1, "sha2")
        assert store.is_flaky("t")


def test_is_flaky_false_when_stable(tmp_path):
    with HistoryStore(tmp_path / "h.db") as store:
        store.record("t", "passed", 0.1, "sha1")
        store.record("t", "passed", 0.1, "sha2")
        assert not store.is_flaky("t")


def test_is_flaky_respects_lookback(tmp_path):
    with HistoryStore(tmp_path / "h.db") as store:
        store.record("t", "failed", 0.1, "sha_old")
        for i in range(5):
            store.record("t", "passed", 0.1, f"sha{i}")
        assert not store.is_flaky("t", lookback=5)
        assert store.is_flaky("t", lookback=6)


def test_summary(tmp_path):
    with HistoryStore(tmp_path / "h.db") as store:
        store.record("t1", "passed", 0.1, "sha1")
        store.record("t2", "passed", 0.1, "sha1")
        store.record("t2", "failed", 0.1, "sha2")
        summaries = {s.test_id: s for s in store.summary()}

        assert summaries["t1"].is_flaky is False
        assert summaries["t1"].total_runs == 1

        assert summaries["t2"].is_flaky is True
        assert summaries["t2"].total_runs == 2
        assert summaries["t2"].pass_count == 1
        assert summaries["t2"].fail_count == 1
        assert summaries["t2"].last_outcome == "failed"
