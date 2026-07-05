"""Layer 1: static Python import dependency graph.

Boring on purpose: parse imports with `ast`, resolve them to files in this
repo, and answer "if file X changes, which test files transitively import
it?". No ML, no heuristics beyond standard Python import semantics.
"""
from __future__ import annotations

import ast
import os
from collections import deque
from dataclasses import dataclass
from pathlib import Path

EXCLUDED_DIRS = {
    ".git", "__pycache__", "venv", ".venv", "env",
    "build", "dist", "node_modules", ".pytest_cache", ".mypy_cache", ".tox",
}


def is_test_file(path: Path) -> bool:
    name = path.name
    return name.startswith("test_") or name.endswith("_test.py")


def discover_python_files(repo_root: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [
            d for d in dirnames
            if d not in EXCLUDED_DIRS and not d.endswith(".egg-info")
        ]
        for name in filenames:
            if name.endswith(".py"):
                files.append(Path(dirpath) / name)
    return files


def _candidate_roots(repo_root: Path) -> list[Path]:
    """Import roots to try, most specific first (src-layout wins over repo root)."""
    roots = []
    src = repo_root / "src"
    if src.is_dir():
        roots.append(src)
    roots.append(repo_root)
    return roots


def _pick_root(file_path: Path, roots: list[Path]) -> Path | None:
    for root in roots:
        if file_path.is_relative_to(root):
            return root
    return None


@dataclass(frozen=True)
class ModuleInfo:
    module: str
    package: str
    is_init: bool


def build_module_index(
    repo_root: Path, files: list[Path]
) -> tuple[dict[str, Path], dict[Path, ModuleInfo]]:
    """Map dotted module names -> file, and file -> (module, package, is_init)."""
    roots = _candidate_roots(repo_root)
    index: dict[str, Path] = {}
    file_info: dict[Path, ModuleInfo] = {}

    for f in files:
        root = _pick_root(f, roots)
        if root is None:
            continue
        parts = list(f.relative_to(root).parts)
        if parts[-1] == "__init__.py":
            is_init = True
            parts = parts[:-1]
        else:
            is_init = False
            parts[-1] = parts[-1][:-3]

        if not parts:
            # A root-level __init__.py has no meaningful dotted name; skip.
            continue

        module = ".".join(parts)
        package = module if is_init else ".".join(parts[:-1])
        index[module] = f
        file_info[f] = ModuleInfo(module=module, package=package, is_init=is_init)

    return index, file_info


def _resolve_relative_base(own_package: str, level: int, module: str | None) -> str:
    if level == 1:
        base_pkg = own_package
    else:
        bits = own_package.split(".") if own_package else []
        cut = level - 1
        bits = bits[: len(bits) - cut] if cut < len(bits) else []
        base_pkg = ".".join(bits)
    if module:
        return f"{base_pkg}.{module}" if base_pkg else module
    return base_pkg


def _import_candidates(tree: ast.AST, info: ModuleInfo) -> set[str]:
    """Every dotted name this file's imports could plausibly refer to.

    Over-generous by design: includes every ancestor package of each import
    (since importing a submodule executes every parent __init__.py) plus both
    readings of `from pkg import name` (name as a submodule, or as an
    attribute inside pkg). Names that don't match anything in this repo are
    just ignored later when looked up against the module index.
    """
    candidates: set[str] = set()

    def add_dotted_chain(dotted: str) -> None:
        parts = dotted.split(".")
        for i in range(1, len(parts) + 1):
            candidates.add(".".join(parts[:i]))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add_dotted_chain(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                base = _resolve_relative_base(info.package, node.level, node.module)
            else:
                base = node.module or ""
            if base:
                add_dotted_chain(base)
            for alias in node.names:
                if alias.name == "*":
                    continue
                candidates.add(f"{base}.{alias.name}" if base else alias.name)

    return candidates


def build_dependency_graph(
    repo_root: Path,
) -> tuple[dict[Path, set[Path]], dict[str, Path]]:
    """Forward graph: file -> set of repo files it imports (directly)."""
    files = discover_python_files(repo_root)
    index, file_info = build_module_index(repo_root, files)
    graph: dict[Path, set[Path]] = {f: set() for f in files}

    for f in files:
        info = file_info.get(f)
        if info is None:
            continue
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
        except (SyntaxError, UnicodeDecodeError):
            continue

        for candidate in _import_candidates(tree, info):
            target = index.get(candidate)
            if target is not None and target != f:
                graph[f].add(target)

    return graph, index


def find_impacted(
    graph: dict[Path, set[Path]], changed_files: set[Path]
) -> dict[Path, list[Path]]:
    """Reverse-BFS from changed files. Returns file -> chain from the
    originating changed file to that file (inclusive of both ends)."""
    reverse: dict[Path, list[Path]] = {f: [] for f in graph}
    for src, targets in graph.items():
        for t in targets:
            reverse.setdefault(t, []).append(src)
    for deps in reverse.values():
        deps.sort()

    visited: dict[Path, list[Path]] = {}
    queue: deque[Path] = deque()
    for c in sorted(changed_files):
        if c not in visited:
            visited[c] = [c]
            queue.append(c)

    while queue:
        current = queue.popleft()
        for importer in reverse.get(current, ()):
            if importer not in visited:
                visited[importer] = visited[current] + [importer]
                queue.append(importer)

    return visited
