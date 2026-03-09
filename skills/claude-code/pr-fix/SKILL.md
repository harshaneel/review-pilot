---
name: pr-fix
description: Review current changes using ReviewPilot, then fix actionable findings
allowed-tools: Bash, Read, Edit, Write, Grep, Glob, mcp__review-pilot__review_diff, mcp__review-pilot__review_staged, mcp__review-pilot__health_check
---

# PR Fix

Review current changes using ReviewPilot and fix actionable findings.

## Instructions

1. Determine what to review:
   - Run `git diff --cached --quiet` to check for staged changes.
   - If there are staged changes, use `review_staged`.
   - Otherwise, use `review_diff` to review the branch diff against the base.

2. Call the appropriate ReviewPilot MCP tool with `repo_path` set to the current working directory.

3. Analyze the feedback:
   - If the review says "No significant issues found", report that and stop.
   - Identify actionable findings (high or medium severity with high or medium confidence).
   - Skip low-confidence or speculative findings.

4. Fix the actionable findings:
   - Read each affected file before making changes.
   - Apply the suggested fix or an equivalent correction.
   - Keep changes minimal — only fix what the review flagged.

5. Re-run the review to confirm the fixes address the feedback.

6. Summarize:
   - What was found (with severities).
   - What was fixed.
   - What was skipped and why (if anything).
   - Review Summary in this format example:
       - Model: <gpt-5.3-codex> | Passes: <8 + validator> | Semantic context: (yes | no | skipped) | Tokens: <123,456> | Est. cost: <$0.62>
