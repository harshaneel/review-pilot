from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from review_pilot.lib.config import get_config
from review_pilot.lib.context import build_repo_context, get_semantic_context
from review_pilot.lib.deps import get_dependency_files
from review_pilot.lib.git_ops import get_changed_files, get_diff, run_git
from review_pilot.lib.review import probe_openai_model, run_review_pipeline

mcp = FastMCP("review-pilot")


def _run_review_diff_impl(repo_path: str, base_branch: str | None, model: str) -> str:
    diff = get_diff(repo_path, base_branch)
    if not diff.strip():
        return "No changes found between the current branch and the base branch."
    changed_files = get_changed_files(repo_path, base_branch, staged=False)
    dep_files = get_dependency_files(repo_path, changed_files)
    semantic_context = get_semantic_context(repo_path, changed_files)
    context = build_repo_context(repo_path, changed_files, dep_files=dep_files, semantic_context=semantic_context)
    return run_review_pipeline(diff, context, model, semantic_search_used=bool(semantic_context))


@mcp.tool()
def review_diff(
    repo_path: str,
    base_branch: str | None = None,
    model: str | None = None,
) -> str:
    """Review base...HEAD changes with static and semantic repository context.

    Args:
        repo_path: Absolute path to the git repository.
        base_branch: Branch to diff against (defaults to origin HEAD, usually main).
        model: OpenAI model to use for the review (default: from config.yaml).
    """
    if not os.environ.get("OPENAI_API_KEY"):
        return "Error: OPENAI_API_KEY is not set. Add it to .env or your environment."
    cfg = get_config()
    model = model or cfg.model
    try:
        return _run_review_diff_impl(repo_path, base_branch, model)
    except RuntimeError as e:
        return f"Error: unable to compute diff or run review: {e}"
    except Exception as e:
        return f"Error: review failed: {e.__class__.__name__}: {e}"


@mcp.tool()
def review_staged(
    repo_path: str,
    model: str | None = None,
) -> str:
    """Review currently staged changes with static and semantic repository context.

    Args:
        repo_path: Absolute path to the git repository.
        model: OpenAI model to use for the review (default: from config.yaml).
    """
    if not os.environ.get("OPENAI_API_KEY"):
        return "Error: OPENAI_API_KEY is not set. Add it to .env or your environment."
    cfg = get_config()
    model = model or cfg.model
    try:
        diff = run_git(repo_path, ["diff", "--cached"])
        if not diff.strip():
            return "No staged changes found."
        changed_files = get_changed_files(repo_path, staged=True)
        dep_files = get_dependency_files(repo_path, changed_files)
        semantic_context = get_semantic_context(repo_path, changed_files)
        context = build_repo_context(repo_path, changed_files, dep_files=dep_files, semantic_context=semantic_context)
        return run_review_pipeline(diff, context, model, semantic_search_used=bool(semantic_context))
    except RuntimeError as e:
        return f"Error: unable to compute diff or run review: {e}"
    except Exception as e:
        return f"Error: review failed: {e.__class__.__name__}: {e}"


@mcp.tool()
def health_check(
    model: str | None = None,
    live_api_check: bool = False,
) -> str:
    """Report MCP readiness and optionally run a live OpenAI probe."""
    cfg = get_config()
    model = model or cfg.model
    api_key_set = bool(os.environ.get("OPENAI_API_KEY"))

    lines = [
        "review-pilot MCP health check",
        f"- OPENAI_API_KEY: {'set' if api_key_set else 'missing and required'}",
        f"- OPENAI_MODEL: {model}",
        f"- CK_BIN: {cfg.ck_bin or 'not found (semantic context will be skipped)'}",
        f"- REVIEW_PASSES: {cfg.review_passes}",
        f"- ENABLE_VALIDATOR_PASS: {'yes' if cfg.enable_validator_pass else 'no'}",
        f"- live_api_check: {'enabled' if live_api_check else 'disabled'}",
    ]

    if live_api_check:
        if not api_key_set:
            lines.append("- OpenAI probe: skipped (OPENAI_API_KEY missing)")
        else:
            ok, detail = probe_openai_model(model)
            lines.append(f"- OpenAI probe: {'ok' if ok else 'failed'}")
            lines.append(f"  detail: {detail}")
    else:
        lines.append("- OpenAI probe: skipped (set live_api_check=true to run)")

    return "\n".join(lines)
