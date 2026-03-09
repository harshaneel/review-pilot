# PR Check — ReviewPilot skill for Cursor

Review current changes and summarize findings without making any changes.

## Steps

1. Check for staged changes:
   ```bash
   git diff --cached --quiet
   ```
   - If staged changes exist → use `review_staged` MCP tool.
   - Otherwise → use `review_diff` MCP tool.

2. Call the tool with `repo_path` set to the workspace root.

3. Summarize findings grouped by severity (high → medium → low). Include file, line, and a one-line description for each. Do NOT modify any code. Report the final review summary at the end for model, context, tokens, costs, etc.
