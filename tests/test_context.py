from __future__ import annotations

from pathlib import Path

from review_pilot.lib.context import _safe_read_text, build_repo_context


def test_safe_read_normal_file(tmp_path: Path) -> None:
    f = tmp_path / "hello.txt"
    f.write_text("hello world")
    assert _safe_read_text(f, max_chars=1000) == "hello world"


def test_safe_read_truncates_large_file(tmp_path: Path) -> None:
    f = tmp_path / "big.txt"
    f.write_text("x" * 500)
    result = _safe_read_text(f, max_chars=100)
    assert len(result.splitlines()[0]) == 100
    assert "[truncated]" in result


def test_safe_read_binary_file(tmp_path: Path) -> None:
    f = tmp_path / "data.bin"
    f.write_bytes(b"\x00\x01\x80\xff" * 100)
    result = _safe_read_text(f, max_chars=1000)
    assert "binary" in result or "non-utf8" in result


def test_safe_read_missing_file(tmp_path: Path) -> None:
    f = tmp_path / "nope.txt"
    result = _safe_read_text(f, max_chars=1000)
    assert "unable to read" in result


def test_build_context_includes_overview_files(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# My Project")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "test"')

    ctx = build_repo_context(str(tmp_path), changed_files=[])
    assert "# My Project" in ctx
    assert 'name = "test"' in ctx


def test_build_context_includes_changed_files(tmp_path: Path) -> None:
    src = tmp_path / "app.py"
    src.write_text("def main(): pass")

    ctx = build_repo_context(str(tmp_path), changed_files=["app.py"])
    assert "changed:app.py" in ctx
    assert "def main(): pass" in ctx


def test_build_context_includes_dep_files(tmp_path: Path) -> None:
    dep = tmp_path / "utils.py"
    dep.write_text("def helper(): pass")

    ctx = build_repo_context(str(tmp_path), changed_files=[], dep_files=["utils.py"])
    assert "dep:utils.py" in ctx
    assert "def helper(): pass" in ctx


def test_build_context_respects_budget(tmp_path: Path) -> None:
    """Context building should stop adding files when budget is exhausted."""
    for i in range(10):
        (tmp_path / f"file{i}.py").write_text("x" * 500)

    changed = [f"file{i}.py" for i in range(10)]
    ctx = build_repo_context(str(tmp_path), changed_files=changed, max_total_chars=2000)
    assert "context budget reached" in ctx


def test_build_context_dep_budget(tmp_path: Path) -> None:
    """Dep files should also respect the total budget."""
    (tmp_path / "changed.py").write_text("x" * 200)
    for i in range(10):
        (tmp_path / f"dep{i}.py").write_text("y" * 500)

    dep_files = [f"dep{i}.py" for i in range(10)]
    ctx = build_repo_context(
        str(tmp_path), changed_files=["changed.py"], dep_files=dep_files, max_total_chars=2000
    )
    assert "context budget reached" in ctx


def test_build_context_semantic_truncated(tmp_path: Path) -> None:
    """Semantic context should be truncated if budget is tight."""
    semantic = "s" * 5000
    ctx = build_repo_context(
        str(tmp_path), changed_files=[], semantic_context=semantic, max_total_chars=2000
    )
    assert "[truncated]" in ctx
    assert len(ctx) <= 2100  # small overhead from section header


def test_build_context_empty_repo(tmp_path: Path) -> None:
    ctx = build_repo_context(str(tmp_path), changed_files=[])
    assert ctx == "No repository context available."
