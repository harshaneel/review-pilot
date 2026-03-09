from __future__ import annotations

import subprocess


def run_git(repo_path: str, args: list[str]) -> str:
    """Run a git command in the target repo and return stdout or raise on failure."""
    result = subprocess.run(
        ["git", *args],
        cwd=repo_path,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def resolve_base_branch(repo_path: str, base: str | None = None) -> str:
    """Resolve the comparison base branch, defaulting to origin/HEAD then main."""
    if base is None:
        try:
            head_ref = run_git(repo_path, ["symbolic-ref", "refs/remotes/origin/HEAD"])
            base = head_ref.strip().replace("refs/remotes/origin/", "")
        except RuntimeError:
            base = "main"
    return base


def get_diff(repo_path: str, base: str | None = None) -> str:
    """Return the diff between resolved base branch and HEAD."""
    resolved_base = resolve_base_branch(repo_path, base)
    return run_git(repo_path, ["diff", f"{resolved_base}...HEAD"])


def get_changed_files(repo_path: str, base: str | None = None, staged: bool = False) -> list[str]:
    """List changed file paths for either staged changes or base...HEAD diff."""
    if staged:
        output = run_git(repo_path, ["diff", "--cached", "--name-only"])
    else:
        resolved_base = resolve_base_branch(repo_path, base)
        output = run_git(repo_path, ["diff", "--name-only", f"{resolved_base}...HEAD"])
    return [line.strip() for line in output.splitlines() if line.strip()]
