from pathlib import Path

from ripple.pygraph import (
    build_dependency_graph,
    find_impacted,
    is_test_file,
)


def write(root: Path, rel: str, content: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return p


def test_is_test_file():
    assert is_test_file(Path("tests/test_foo.py"))
    assert is_test_file(Path("tests/foo_test.py"))
    assert not is_test_file(Path("src/foo.py"))


def test_direct_import_flat_layout(tmp_path):
    write(tmp_path, "app.py", "def run(): pass\n")
    write(tmp_path, "tests/test_app.py", "import app\n\ndef test_run():\n    app.run()\n")

    graph, index = build_dependency_graph(tmp_path)
    app = tmp_path / "app.py"
    test_app = tmp_path / "tests" / "test_app.py"

    assert index["app"] == app
    assert app in graph[test_app]

    impacted = find_impacted(graph, {app})
    assert test_app in impacted
    assert impacted[test_app] == [app, test_app]


def test_src_layout_and_from_import(tmp_path):
    write(tmp_path, "src/pkg/__init__.py", "")
    write(tmp_path, "src/pkg/util.py", "def helper():\n    return 1\n")
    write(
        tmp_path,
        "tests/test_util.py",
        "from pkg.util import helper\n\ndef test_helper():\n    assert helper() == 1\n",
    )

    graph, index = build_dependency_graph(tmp_path)
    util = tmp_path / "src" / "pkg" / "util.py"
    init = tmp_path / "src" / "pkg" / "__init__.py"
    test_util = tmp_path / "tests" / "test_util.py"

    assert index["pkg.util"] == util
    # from-import of a submodule pulls in both the submodule and its parent package.
    assert util in graph[test_util]
    assert init in graph[test_util]

    impacted = find_impacted(graph, {util})
    assert test_util in impacted


def test_transitive_impact_chain(tmp_path):
    write(tmp_path, "src/pkg/__init__.py", "")
    write(tmp_path, "src/pkg/low.py", "VALUE = 1\n")
    write(tmp_path, "src/pkg/mid.py", "from pkg.low import VALUE\n")
    write(
        tmp_path,
        "tests/test_mid.py",
        "from pkg import mid\n\ndef test_it():\n    pass\n",
    )

    graph, _ = build_dependency_graph(tmp_path)
    low = tmp_path / "src" / "pkg" / "low.py"
    test_mid = tmp_path / "tests" / "test_mid.py"

    impacted = find_impacted(graph, {low})
    assert test_mid in impacted
    chain = impacted[test_mid]
    assert chain[0] == low
    assert chain[-1] == test_mid


def test_relative_import(tmp_path):
    write(tmp_path, "src/pkg/__init__.py", "")
    write(tmp_path, "src/pkg/a.py", "VALUE = 1\n")
    write(tmp_path, "src/pkg/b.py", "from .a import VALUE\n")
    write(
        tmp_path,
        "tests/test_b.py",
        "from pkg.b import VALUE\n\ndef test_it():\n    pass\n",
    )

    graph, _ = build_dependency_graph(tmp_path)
    a = tmp_path / "src" / "pkg" / "a.py"
    b = tmp_path / "src" / "pkg" / "b.py"

    assert a in graph[b]

    impacted = find_impacted(graph, {a})
    test_b = tmp_path / "tests" / "test_b.py"
    assert test_b in impacted


def test_unrelated_file_not_impacted(tmp_path):
    write(tmp_path, "src/pkg/__init__.py", "")
    write(tmp_path, "src/pkg/a.py", "VALUE = 1\n")
    write(tmp_path, "src/pkg/unrelated.py", "OTHER = 2\n")
    write(tmp_path, "tests/test_a.py", "from pkg.a import VALUE\n")
    write(tmp_path, "tests/test_unrelated.py", "from pkg.unrelated import OTHER\n")

    graph, _ = build_dependency_graph(tmp_path)
    a = tmp_path / "src" / "pkg" / "a.py"

    impacted = find_impacted(graph, {a})
    test_unrelated = tmp_path / "tests" / "test_unrelated.py"
    assert test_unrelated not in impacted


def test_excludes_venv_and_pycache(tmp_path):
    write(tmp_path, "venv/lib/site.py", "import os\n")
    write(tmp_path, "__pycache__/junk.py", "x = 1\n")
    write(tmp_path, "app.py", "x = 1\n")

    graph, _ = build_dependency_graph(tmp_path)
    paths = set(graph.keys())
    assert (tmp_path / "app.py") in paths
    assert not any("venv" in p.relative_to(tmp_path).parts for p in paths)
    assert not any("__pycache__" in p.relative_to(tmp_path).parts for p in paths)
