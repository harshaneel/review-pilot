#!/usr/bin/env python3
"""Add the review-pilot MCP server entry to a JSON config file.

Usage: python3 scripts/add_mcp.py <config_path> <project_root>

Merges into the existing file without clobbering other entries.
"""

import json
import os
import sys
from pathlib import Path

if len(sys.argv) != 3:
    print(f"Usage: {sys.argv[0]} <config_path> <project_root>", file=sys.stderr)
    sys.exit(1)

config_path, project_root = sys.argv[1], sys.argv[2]
Path(config_path).parent.mkdir(parents=True, exist_ok=True)

try:
    with open(config_path) as f:
        config = json.load(f)
    if not isinstance(config, dict):
        config = {}
except FileNotFoundError:
    config = {}
except json.JSONDecodeError as e:
    print(f"Error: Invalid JSON in {config_path}: {e}", file=sys.stderr)
    sys.exit(1)
except OSError as e:
    print(f"Error: Cannot read {config_path}: {e}", file=sys.stderr)
    sys.exit(1)

servers = config.setdefault("mcpServers", {})
servers["review-pilot"] = {
    "type": "stdio",
    "command": sys.executable,
    "args": ["-m", "review_pilot"],
    "cwd": project_root,
    "env": {"OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY", "${OPENAI_API_KEY}")},
}

with open(config_path, "w") as f:
    json.dump(config, f, indent=2)
    f.write("\n")
