---
name: pr-check
description: Review current changes using ReviewPilot and summarize findings without fixing
allowed-tools: Bash, mcp__review-pilot__review_diff, mcp__review-pilot__review_staged, mcp__review-pilot__health_check
---

# PR Check

Review current changes using ReviewPilot and summarize findings without making any changes.

## Instructions

1. Determine what to review:
   - Run `git diff --cached --quiet` to check for staged changes.
   - If there are staged changes, use `review_staged`.
   - Otherwise, use `review_diff` to review the branch diff against the base.

2. Call the appropriate ReviewPilot MCP tool with `repo_path` set to the current working directory.

3. Summarize the feedback:
   - List all findings grouped by severity (high → medium → low).
   - Include the file, line, and a one-line description for each finding.
   - Do NOT fix or modify any code. Only report what was found.
   - If the review says "No significant issues found", report that and stop.
   - Review Summary in this format example:
       - Model: <gpt-5.3-codex> | Passes: <8 + validator> | Semantic context: (yes | no | skipped) | Tokens: <123,456> | Est. cost: <$0.62>
