from __future__ import annotations

import re
import subprocess
from pathlib import Path

from review_pilot.lib.config import MAX_CHANGED_FILES, MAX_DEP_FILES

_IMPORT_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    ".py": [
        re.compile(r"^\s*(?:from|import)\s+([\w.]+)", re.MULTILINE),
    ],
    ".js": [
        re.compile(r"""^\s*import\s+.*?from\s+['"]([^'"]+)['"]""", re.MULTILINE),
        re.compile(r"""^\s*(?:const|let|var)\s+.*?=\s*require\(\s*['"]([^'"]+)['"]\s*\)""", re.MULTILINE),
    ],
    ".go": [
        re.compile(r'^\s*"([^"]+)"', re.MULTILINE),
    ],
    ".java": [
        # import com.foo.Bar; / import static com.foo.Bar.method;
        re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+);", re.MULTILINE),
    ],
    ".rs": [
        # use crate::foo::bar / use super::baz / use std::io
        re.compile(r"^\s*use\s+([\w:]+(?:::\w+)*)", re.MULTILINE),
        # mod foo; (declares a submodule)
        re.compile(r"^\s*mod\s+(\w+)\s*;", re.MULTILINE),
    ],
    ".rb": [
        # require "foo/bar" / require 'foo'
        re.compile(r"""^\s*require\s+['"]([^'"]+)['"]""", re.MULTILINE),
        # require_relative "foo/bar"
        re.compile(r"""^\s*require_relative\s+['"]([^'"]+)['"]""", re.MULTILINE),
    ],
}
_IMPORT_PATTERNS[".ts"] = _IMPORT_PATTERNS[".js"]
_IMPORT_PATTERNS[".tsx"] = _IMPORT_PATTERNS[".js"]
_IMPORT_PATTERNS[".jsx"] = _IMPORT_PATTERNS[".js"]
_IMPORT_PATTERNS[".kt"] = [
    # Kotlin: import com.foo.Bar (no semicolon)
    re.compile(r"^\s*import\s+([\w.]+)\s*$", re.MULTILINE),
]

SOURCE_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".kt", ".rb"}


def _extract_imports(file_path: Path) -> list[str]:
    """Extract import strings from a source file using language-aware regex."""
    suffix = file_path.suffix.lower()
    patterns = _IMPORT_PATTERNS.get(suffix)
    if not patterns:
        return []
    try:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    raw: list[str] = []
    for pat in patterns:
        raw.extend(pat.findall(text))
    return raw


def _resolve_import_to_path(repo: Path, import_str: str, source_file: Path) -> Path | None:
    """Try to resolve an import string to a file path in the repo."""
    dotted = import_str.replace(".", "/")
    candidates: list[Path] = [
        # Python dotted import: foo.bar.baz -> foo/bar/baz.py
        repo / f"{dotted}.py",
        repo / dotted / "__init__.py",
        # Java/Kotlin: com.foo.Bar -> com/foo/Bar.java / .kt
        repo / f"{dotted}.java",
        repo / f"{dotted}.kt",
    ]

    # Common Java source roots
    for src_root in ("src/main/java", "src/main/kotlin", "src"):
        candidates.append(repo / src_root / f"{dotted}.java")
        candidates.append(repo / src_root / f"{dotted}.kt")

    # Rust: use crate::foo::bar -> src/foo/bar.rs or src/foo/bar/mod.rs
    # Also: mod foo -> foo.rs or foo/mod.rs (relative to source file)
    rust_path = import_str.replace("::", "/")
    # Strip crate/ prefix — it refers to the crate root (src/)
    rust_path_no_crate = rust_path.removeprefix("crate/")
    for rp in (rust_path, rust_path_no_crate):
        candidates.append(repo / "src" / f"{rp}.rs")
        candidates.append(repo / "src" / rp / "mod.rs")
        candidates.append(repo / f"{rp}.rs")
        candidates.append(repo / rp / "mod.rs")
    # super:: resolves relative to source file's parent
    if import_str.startswith("super::"):
        rel = import_str.removeprefix("super::").replace("::", "/")
        base = source_file.parent.parent
        candidates.append(base / f"{rel}.rs")
        candidates.append(base / rel / "mod.rs")

    # Ruby: require_relative resolves from source file, require from repo root
    if import_str.startswith("."):
        base = source_file.parent
        for ext in ("", ".py", ".ts", ".tsx", ".js", ".jsx", ".rb"):
            candidates.append(base / (import_str + ext))
            candidates.append(base / import_str / f"index{ext}")
    else:
        for ext in ("", ".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rb"):
            candidates.append(repo / (import_str + ext))
            candidates.append(repo / import_str / f"index{ext}")
        # Ruby lib/ convention
        candidates.append(repo / "lib" / f"{import_str}.rb")
        candidates.append(repo / "lib" / import_str / f"{Path(import_str).name}.rb")

    for candidate in candidates:
        try:
            resolved = candidate.resolve()
            if resolved.is_file() and str(resolved).startswith(str(repo.resolve())):
                return resolved
        except OSError:
            continue
    return None


def _find_reverse_deps(repo_path: str, changed_files: list[str]) -> list[str]:
    """Find files that import/reference the changed files using git grep."""
    stems: set[str] = set()
    for f in changed_files:
        p = Path(f)
        stems.add(p.stem)
        parts = list(p.with_suffix("").parts)
        if parts:
            stems.add(".".join(parts))

    if not stems:
        return []

    pattern = "|".join(re.escape(s) for s in sorted(stems))
    try:
        result = subprocess.run(
            ["git", "grep", "-l", "-E", pattern],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (subprocess.TimeoutExpired, OSError):
        return []

    if result.returncode != 0:
        return []

    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def get_dependency_files(
    repo_path: str,
    changed_files: list[str],
) -> list[str]:
    """Collect direct dependency files: imports from changed files + reverse deps."""
    repo = Path(repo_path)
    changed_set = {str((repo / f).resolve()) for f in changed_files}
    dep_paths: set[str] = set()

    for rel_path in changed_files[:MAX_CHANGED_FILES]:
        file_path = repo / rel_path
        if not file_path.is_file():
            continue
        for imp in _extract_imports(file_path):
            resolved = _resolve_import_to_path(repo, imp, file_path)
            if resolved and str(resolved) not in changed_set:
                try:
                    dep_paths.add(str(resolved.relative_to(repo.resolve())))
                except ValueError:
                    continue

    for rev_dep in _find_reverse_deps(repo_path, changed_files):
        resolved = (repo / rev_dep).resolve()
        if str(resolved) not in changed_set:
            dep_paths.add(rev_dep)

    dep_list = sorted(
        p for p in dep_paths
        if Path(p).suffix in SOURCE_EXTS
    )
    return dep_list[:MAX_DEP_FILES]
