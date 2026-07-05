import subprocess
from pathlib import Path

import pytest

from ripple.diff import get_changed_files
from ripple.errors import RippleError


def run(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def git_repo(tmp_path):
    repo = tmp_path
    run(repo, "init", "-q", "-b", "main")
    run(repo, "config", "user.email", "test@example.com")
    run(repo, "config", "user.name", "Test")
    (repo / "a.py").write_text("x = 1\n")
    run(repo, "add", "a.py")
    run(repo, "commit", "-q", "-m", "init")
    return repo


def test_no_changes(git_repo):
    assert get_changed_files(git_repo, "main") == []


def test_committed_change_on_branch(git_repo):
    run(git_repo, "checkout", "-q", "-b", "feature")
    (git_repo / "b.py").write_text("y = 2\n")
    run(git_repo, "add", "b.py")
    run(git_repo, "commit", "-q", "-m", "add b")

    assert get_changed_files(git_repo, "main") == ["b.py"]


def test_uncommitted_change(git_repo):
    (git_repo / "a.py").write_text("x = 2\n")
    assert get_changed_files(git_repo, "main") == ["a.py"]


def test_untracked_file(git_repo):
    (git_repo / "c.py").write_text("z = 3\n")
    assert get_changed_files(git_repo, "main") == ["c.py"]


def test_invalid_base_raises(git_repo):
    with pytest.raises(RippleError):
        get_changed_files(git_repo, "does-not-exist")
