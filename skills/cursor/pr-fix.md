# PR Fix — ReviewPilot skill for Cursor

Review current changes, then fix actionable findings.

## Steps

1. Check for staged changes:
   ```bash
   git diff --cached --quiet
   ```
   - If staged changes exist → use `review_staged` MCP tool.
   - Otherwise → use `review_diff` MCP tool.

2. Call the tool with `repo_path` set to the workspace root.

3. If "No significant issues found", report that and stop.

4. For each actionable finding (high/medium severity, high/medium confidence):
   - Read the affected file.
   - Apply the suggested fix or an equivalent correction.
   - Keep changes minimal — only fix what was flagged.

5. Re-run the review to confirm fixes.

6. Summarize what was found, what was fixed, and what was skipped. Report the final review summary at the end for model, context, tokens, costs, etc.
