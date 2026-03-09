from __future__ import annotations

import subprocess
from pathlib import Path

from review_pilot.lib.config import (
    MAX_CHANGED_FILES,
    MAX_CONTEXT_CHARS,
    MAX_DEP_FILE_CHARS,
    MAX_FILE_CHARS,
    MAX_SEMANTIC_CONTEXT_CHARS,
    DEFAULT_SEMANTIC_TOP_K,
    get_config,
)


def _safe_read_text(file_path: Path, max_chars: int) -> str:
    """Read UTF-8 text with graceful handling for binary, unreadable, and large files."""
    try:
        text = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return "<binary or non-utf8 file skipped>"
    except OSError as exc:
        return f"<unable to read file: {exc}>"
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [truncated]"
    return text


def get_semantic_context(
    repo_path: str,
    changed_files: list[str],
    top_k: int = DEFAULT_SEMANTIC_TOP_K,
) -> str:
    """Fetch semantic context for changed files using ck if available."""
    ck_bin = get_config().ck_bin
    if not ck_bin:
        return ""

    query = "PR review context for changed files: " + ", ".join(changed_files[:MAX_CHANGED_FILES])
    try:
        result = subprocess.run(
            [ck_bin, "--sem", "--limit", str(top_k), query, repo_path],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except FileNotFoundError:
        return "<ck not found — install with: cargo install ck-search>"
    except subprocess.TimeoutExpired:
        return "<ck semantic search timed out>"

    if result.returncode != 0:
        stderr = result.stderr.strip() or "unknown error"
        return f"<ck semantic search failed: {stderr}>"

    output = result.stdout.strip()
    if not output:
        return ""
    if len(output) > MAX_SEMANTIC_CONTEXT_CHARS:
        return output[:MAX_SEMANTIC_CONTEXT_CHARS] + "\n... [truncated]"
    return output


def build_repo_context(
    repo_path: str,
    changed_files: list[str],
    dep_files: list[str] | None = None,
    semantic_context: str = "",
    max_total_chars: int = MAX_CONTEXT_CHARS,
) -> str:
    """Build a bounded context bundle from project metadata, changed files, deps, and semantic hits."""
    repo = Path(repo_path)
    sections: list[str] = []
    consumed = 0

    overview_files = ["README.md", "README", "pyproject.toml", "package.json", "go.mod"]
    for rel_path in overview_files:
        file_path = repo / rel_path
        if not file_path.is_file():
            continue
        content = _safe_read_text(file_path, max_chars=2_000)
        chunk = f"## {rel_path}\n{content}\n"
        if consumed + len(chunk) > max_total_chars:
            break
        sections.append(chunk)
        consumed += len(chunk)

    for rel_path in changed_files[:MAX_CHANGED_FILES]:
        file_path = repo / rel_path
        if not file_path.is_file():
            continue
        content = _safe_read_text(file_path, max_chars=MAX_FILE_CHARS)
        chunk = f"## changed:{rel_path}\n{content}\n"
        if consumed + len(chunk) > max_total_chars:
            sections.append("## context\n... [context budget reached]")
            break
        sections.append(chunk)
        consumed += len(chunk)

    if dep_files:
        for rel_path in dep_files:
            file_path = repo / rel_path
            if not file_path.is_file():
                continue
            content = _safe_read_text(file_path, max_chars=MAX_DEP_FILE_CHARS)
            chunk = f"## dep:{rel_path}\n{content}\n"
            if consumed + len(chunk) > max_total_chars:
                sections.append("## context\n... [context budget reached]")
                break
            sections.append(chunk)
            consumed += len(chunk)

    if semantic_context:
        chunk = f"## semantic_context\n{semantic_context}\n"
        if consumed + len(chunk) <= max_total_chars:
            sections.append(chunk)
        else:
            remaining = max_total_chars - consumed
            if remaining > 64:
                sections.append(chunk[:remaining] + "\n... [truncated]")

    return "\n".join(sections) if sections else "No repository context available."
