import subprocess
from pathlib import Path

import pytest

from ripple.analyze import run_analysis


def run(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def write(root: Path, rel: str, content: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return p


@pytest.fixture
def repo(tmp_path):
    r = tmp_path
    run(r, "init", "-q", "-b", "main")
    run(r, "config", "user.email", "test@example.com")
    run(r, "config", "user.name", "Test")

    write(r, "src/pkg/__init__.py", "")
    write(r, "src/pkg/core.py", "def add(a, b):\n    return a + b\n")
    write(r, "src/pkg/unrelated.py", "OTHER = 1\n")
    write(
        r,
        "tests/test_core.py",
        "from pkg.core import add\n\ndef test_add():\n    assert add(1, 2) == 3\n",
    )
    write(
        r,
        "tests/test_unrelated.py",
        "from pkg.unrelated import OTHER\n\ndef test_it():\n    assert OTHER == 1\n",
    )
    write(r, "README.md", "# demo\n")

    run(r, "add", "-A")
    run(r, "commit", "-q", "-m", "init")
    return r


def test_no_changes_means_no_impacted_tests(repo):
    result = run_analysis(repo, "main")
    assert result.changed_files == []
    assert result.impacted_tests == []
    assert set(result.all_tests) == {"tests/test_core.py", "tests/test_unrelated.py"}


def test_changing_core_impacts_only_its_test(repo):
    (repo / "src" / "pkg" / "core.py").write_text(
        "def add(a, b):\n    return a + b + 0\n"
    )

    result = run_analysis(repo, "main")
    assert result.changed_files == ["src/pkg/core.py"]

    impacted_names = {t.test_file for t in result.impacted_tests}
    assert impacted_names == {"tests/test_core.py"}
    assert result.skipped_tests == ["tests/test_unrelated.py"]


def test_non_python_change_is_unexplained(repo):
    (repo / "README.md").write_text("# demo\n\nchanged\n")

    result = run_analysis(repo, "main")
    assert result.unexplained_changes == ["README.md"]
    assert result.impacted_tests == []


def test_directly_changed_test_file_is_impacted(repo):
    write(repo, "tests/test_unrelated.py", "def test_it():\n    assert True\n")

    result = run_analysis(repo, "main")
    impacted_names = {t.test_file for t in result.impacted_tests}
    assert "tests/test_unrelated.py" in impacted_names
