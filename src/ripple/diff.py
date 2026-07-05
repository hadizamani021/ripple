"""Git diff wrapper: figure out which files changed relative to a base branch.

Combines three sources so `ripple analyze` is useful both in CI (comparing a
PR branch to its base) and locally (before you've even committed):

  1. Committed changes since the merge-base with `base`.
  2. Uncommitted changes in the working tree (staged + unstaged) vs HEAD.
  3. Untracked new files (respecting .gitignore).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from ripple.errors import RippleError


def _run_git(repo_root: Path, args: list[str]) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RippleError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def get_head_sha(repo_root: Path) -> str:
    return _run_git(repo_root, ["rev-parse", "HEAD"]).strip()


def get_changed_files(repo_root: Path, base: str) -> list[str]:
    """Return repo-relative paths of everything changed vs `base`, deduped and sorted."""
    merge_base = _run_git(repo_root, ["merge-base", base, "HEAD"]).strip()
    committed = _run_git(repo_root, ["diff", "--name-only", merge_base, "HEAD"])
    uncommitted = _run_git(repo_root, ["diff", "--name-only", "HEAD"])
    untracked = _run_git(repo_root, ["ls-files", "--others", "--exclude-standard"])

    changed: set[str] = set()
    for blob in (committed, uncommitted, untracked):
        for line in blob.splitlines():
            line = line.strip()
            if line:
                changed.add(line)
    return sorted(changed)
