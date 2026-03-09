from __future__ import annotations

import random
from dataclasses import dataclass, field

from openai import OpenAI

from review_pilot.lib.config import (
    DEFAULT_PRICING,
    MAX_REVIEW_FINDINGS,
    MODEL_PRICING,
    get_config,
)

REVIEW_SYSTEM_PROMPT = """You are a principal engineer performing a high-signal pull request review.

Priorities:
1. Correctness bugs and logic regressions
2. Security and data exposure risks
3. Concurrency, reliability, and failure-mode issues
4. Performance risks with realistic impact
5. Missing tests for risky behavior changes

Context sections:
- `changed:` — full content of modified files
- `dep:` — direct dependencies (files imported by or importing the changed files)
- `semantic_context` — semantically related code from the repo

Rules:
- Use repository context, changed files, AND dependency files to reason about behavior, not only the diff.
- Pay special attention to dep: files — they reveal how changed code is called and what it depends on. Look for callers that may break due to signature changes, missing validation, or changed semantics.
- Focus on actionable defects. Skip style nits, broad refactors, and speculative concerns.
- Do two passes: (1) blocking issues (correctness, security, concurrency, reliability), then (2) meaningful non-blocking efficiency issues (redundant I/O, duplicate queries, unnecessary calls).
- Trace call chains across touched files/functions to catch cross-boundary regressions and duplicated work.
- Perform parity checks across equivalent flows (for example sync vs async handlers, client vs server paths). Flag mismatches in validation, authz, error handling, and state transitions.
- Run an explicit security checklist pass for: input/path sanitization, authz ownership checks, state-transition guards, URL/query encoding, and race conditions.
- Only report issues in these categories: null/none dereference risk, resource leaks, injection/security exposure, concurrency/races, missing critical error handling, logic errors with wrong behavior, and performance issues with measurable impact.
- Only report a finding when you can describe a plausible failure mode with concrete code evidence.
- For each finding, include severity (`high|medium|low`), confidence (`high|medium|low`), impacted file and line(s), why it is a problem, and a concrete fix.
- For each finding, include evidence path as `entrypoint -> helper -> sink` when applicable.
- If a potentially high-impact issue depends on an assumption, include it with medium confidence and state exactly what must be confirmed.
- If prior reviewer comments are present in context, include an `Overlap with prior findings` section with: exact overlap, new findings, and disagreements (with reason).
- If there are no meaningful issues, say `No significant issues found.` and include any residual risk as a short note.
- Prefer concise output."""

REVIEW_USER_PROMPT = """Review this pull request using both diff and repository context.

Output format:
1) Findings (ordered by severity)
   - [severity] file:line - issue
   - Confidence
   - Evidence path (entrypoint -> helper -> sink), if applicable
   - Failure mode
   - Why it matters
   - Suggested fix
2) Test gaps
3) Overlap with prior findings (only if prior comments are provided)
4) Residual risks (optional)

Quality bar:
- Report only findings that are likely true defects with meaningful impact.
- If uncertain, either omit the finding or mark confidence as low and state exactly what evidence is missing.
- Return at most {max_findings} findings.

Repository context:
```
{context}
```

Diff:
```
{diff}
```"""

CONSOLIDATION_SYSTEM_PROMPT = """You are validating and consolidating multiple PR review passes.

Rules:
- Merge duplicate findings into one item.
- Prefer findings that appear in multiple passes.
- Remove likely false positives.
- Keep only actionable defects with concrete evidence.
- Return at most {max_findings} findings, ordered by severity.
- Keep the same output format as requested by the reviewer prompt.
"""


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    api_calls: int = 0

    def add(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.api_calls += 1

    def cost(self, model: str) -> float:
        """Calculate cost in USD based on model pricing."""
        input_price, output_price = MODEL_PRICING.get(model, DEFAULT_PRICING)
        return (self.input_tokens * input_price + self.output_tokens * output_price) / 1_000_000

    def summary(
        self, model: str, passes: int = 1, validator: bool = False, semantic_search: bool = False,
    ) -> str:
        total = self.cost(model)
        lines = [
            "--- Review Summary ---",
            f"Model: {model}",
            f"Review passes: {passes}{' + validator' if validator else ''}",
            f"Semantic search: {'yes' if semantic_search else 'skipped (ck not found)'}",
            f"Tokens: {self.input_tokens:,} input + {self.output_tokens:,} output = {self.input_tokens + self.output_tokens:,} total",
            f"Estimated cost: ${total:.4f}",
        ]
        return "\n".join(lines)


def _extract_usage(response: object) -> tuple[int, int]:
    """Extract (input_tokens, output_tokens) from an OpenAI response object."""
    usage = getattr(response, "usage", None)
    if usage is None:
        return 0, 0
    # Responses API uses input_tokens/output_tokens;
    # Chat API uses prompt_tokens/completion_tokens.
    input_t = 0
    for attr in ("input_tokens", "prompt_tokens"):
        val = getattr(usage, attr, None)
        if isinstance(val, int) and val > 0:
            input_t = val
            break
    output_t = 0
    for attr in ("output_tokens", "completion_tokens"):
        val = getattr(usage, attr, None)
        if isinstance(val, int) and val > 0:
            output_t = val
            break
    return input_t, output_t


def _call_openai(diff: str, context: str, model: str, usage: TokenUsage | None = None) -> str:
    """Send the review request to OpenAI and return the model's review text."""
    client = OpenAI()
    user_prompt = REVIEW_USER_PROMPT.format(
        context=context,
        diff=diff,
        max_findings=MAX_REVIEW_FINDINGS,
    )

    try:
        response = client.responses.create(
            model=model,
            input=[
                {"role": "system", "content": REVIEW_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        if usage:
            usage.add(*_extract_usage(response))
        text = getattr(response, "output_text", "") or ""
        if text.strip():
            return text
    except Exception:
        pass

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": REVIEW_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        if usage:
            usage.add(*_extract_usage(response))
        return response.choices[0].message.content or ""
    except Exception as e:
        return f"Error: Review failed (OpenAI API error: {e.__class__.__name__})."


def _split_diff_sections(diff: str) -> list[str]:
    """Split unified diff into per-file sections preserving headers."""
    marker = "diff --git "
    if marker not in diff:
        return [diff] if diff.strip() else []
    parts = diff.split(marker)
    head = parts[0]
    sections = [head] if head.strip() else []
    sections.extend([marker + part for part in parts[1:] if part.strip()])
    return sections


def _shuffle_diff_for_pass(diff: str, pass_index: int) -> str:
    """Shuffle per-file diff sections for a pass to vary review attention."""
    sections = _split_diff_sections(diff)
    if len(sections) <= 2:
        return diff
    head, file_sections = sections[0], sections[1:]
    rng = random.Random(pass_index)
    rng.shuffle(file_sections)
    return head + "".join(file_sections)


def _consolidate_reviews(
    diff: str,
    context: str,
    model: str,
    pass_outputs: list[str],
    usage: TokenUsage | None = None,
) -> str:
    """Consolidate multi-pass outputs into a final deduplicated review."""
    client = OpenAI()
    combined = "\n\n".join(
        [f"Pass {idx + 1} review:\n{text}" for idx, text in enumerate(pass_outputs)]
    )
    user_prompt = (
        f"Repository context:\n```\n{context}\n```\n\n"
        f"Diff:\n```\n{diff}\n```\n\n"
        f"Candidate findings from multiple passes:\n{combined}\n\n"
        "Produce the final consolidated review."
    )
    system_prompt = CONSOLIDATION_SYSTEM_PROMPT.format(max_findings=MAX_REVIEW_FINDINGS)

    try:
        response = client.responses.create(
            model=model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        if usage:
            usage.add(*_extract_usage(response))
        text = getattr(response, "output_text", "") or ""
        if text.strip():
            return text
    except Exception:
        pass

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        if usage:
            usage.add(*_extract_usage(response))
        return response.choices[0].message.content or ""
    except Exception as e:
        return f"Error: Consolidation failed (OpenAI API error: {e.__class__.__name__})."


def run_review_pipeline(diff: str, context: str, model: str, semantic_search_used: bool = False) -> str:
    """Run single-pass or multi-pass review with optional consolidation."""
    cfg = get_config()
    usage = TokenUsage()

    if cfg.review_passes <= 1:
        review = _call_openai(diff, context, model, usage)
        validator_used = False
    else:
        pass_outputs: list[str] = []
        for pass_index in range(cfg.review_passes):
            pass_diff = _shuffle_diff_for_pass(diff, pass_index + 1)
            pass_outputs.append(_call_openai(pass_diff, context, model, usage))

        if cfg.enable_validator_pass:
            review = _consolidate_reviews(diff, context, model, pass_outputs, usage)
            validator_used = True
        else:
            review = pass_outputs[0]
            validator_used = False

    return f"{review}\n\n{usage.summary(model, passes=cfg.review_passes, validator=validator_used, semantic_search=semantic_search_used)}"


def probe_openai_model(model: str) -> tuple[bool, str]:
    """Run a minimal live probe to verify model+API key connectivity."""
    client = OpenAI()
    try:
        response = client.responses.create(
            model=model,
            input=[{"role": "user", "content": "Reply with exactly: OK"}],
        )
        text = (getattr(response, "output_text", "") or "").strip()
        if text:
            return True, f"responses API ok (reply={text[:80]!r})"
        return True, "responses API ok (empty text)"
    except Exception as responses_exc:
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "Reply with exactly: OK"}],
            )
            text = (response.choices[0].message.content or "").strip()
            return True, f"chat.completions fallback ok (reply={text[:80]!r})"
        except Exception as chat_exc:
            return False, (
                f"responses failed: {responses_exc.__class__.__name__}: {responses_exc}; "
                f"chat fallback failed: {chat_exc.__class__.__name__}: {chat_exc}"
            )
