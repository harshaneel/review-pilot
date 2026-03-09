ROOT_DIR       := $(shell pwd)
CLAUDE_CONFIG  := $(HOME)/.claude.json
CLAUDE_SKILLS  := $(HOME)/.claude/skills
CURSOR_CONFIG  := $(HOME)/.cursor/mcp.json
CURSOR_RULES   := $(HOME)/.cursor/rules
SKILLS         := pr-check pr-fix

.PHONY: check install install-ck start configure-claude configure-cursor setup-claude setup-cursor

# --- Preflight checks ------------------------------------------------------

check:
	@echo "Running preflight checks..."
	@python -c 'import sys; assert sys.version_info >= (3,10), f"Python 3.10+ required, got {sys.version}"' \
		&& echo "  ✓ Python 3.10+" || { echo "  ✗ Python 3.10+ required"; exit 1; }
	@command -v git >/dev/null 2>&1 \
		&& echo "  ✓ git found" || { echo "  ✗ git not found"; exit 1; }
	@command -v pip >/dev/null 2>&1 \
		&& echo "  ✓ pip found" || { echo "  ✗ pip not found"; exit 1; }
	@[ -n "$$OPENAI_API_KEY" ] \
		&& echo "  ✓ OPENAI_API_KEY is set" || { echo "  ✗ OPENAI_API_KEY not set. Run: export OPENAI_API_KEY=sk-..."; exit 1; }
	@CK_BIN_CFG="$$(awk -F: '/^[[:space:]]*ck_bin[[:space:]]*:/ {print $$2; exit}' $(ROOT_DIR)/config.yaml 2>/dev/null | sed -e 's/[[:space:]]*#.*$$//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$$//' -e 's/^"//' -e 's/"$$//' -e "s/^'//" -e "s/'$$//")"; \
	if command -v ck >/dev/null 2>&1; then \
		echo "  ✓ ck found in PATH"; \
	elif [ -n "$$CK_BIN_CFG" ] && [ -x "$$CK_BIN_CFG" ]; then \
		echo "  ✓ ck found at config ck_bin ($$CK_BIN_CFG)"; \
	else \
		echo "  ⚠ ck not found in PATH and no valid config ck_bin path found"; \
		echo "    Highly recommended: install ck for better semantic review context"; \
		echo "    Run: make install-ck"; \
		echo "    https://github.com/nickarino/ck-search"; \
	fi
	@echo "✓ All checks passed"

# --- Install ---------------------------------------------------------------

install:
	@pip install -e ".[dev]" 2>/dev/null || pip install -e .
	@[ -f $(ROOT_DIR)/config.yaml ] || cp $(ROOT_DIR)/config.example.yaml $(ROOT_DIR)/config.yaml
	@$(MAKE) --no-print-directory install-ck || { \
		echo "⚠ Unable to install ck automatically; continuing without it."; \
		echo "  Review quality is better with ck semantic context."; \
	}
	@echo "✓ Install complete"
	@$(MAKE) check

_claude-mcp:
	@[ -f $(CLAUDE_CONFIG) ] || echo '{}' > $(CLAUDE_CONFIG)
	@python scripts/add_mcp.py $(CLAUDE_CONFIG) $(ROOT_DIR)
	@echo "  MCP server → $(CLAUDE_CONFIG)"

_claude-skills:
	@mkdir -p $(CLAUDE_SKILLS)
	@for s in $(SKILLS); do \
		rm -rf $(CLAUDE_SKILLS)/$$s; \
		ln -sf $(ROOT_DIR)/skills/claude-code/$$s $(CLAUDE_SKILLS)/$$s; \
		echo "  Skill /$$s → linked"; \
	done

# --- Cursor ----------------------------------------------------------------

configure-cursor: _cursor-mcp _cursor-rules
	@echo "✓ Cursor configured. Restart to pick up changes."

_cursor-mcp:
	@mkdir -p $(HOME)/.cursor
	@[ -f $(CURSOR_CONFIG) ] || echo '{}' > $(CURSOR_CONFIG)
	@python scripts/add_mcp.py $(CURSOR_CONFIG) $(ROOT_DIR)
	@echo "  MCP server → $(CURSOR_CONFIG)"

_cursor-rules:
	@mkdir -p $(CURSOR_RULES)
	@for s in $(SKILLS); do \
		cp $(ROOT_DIR)/skills/cursor/$$s.md $(CURSOR_RULES)/$$s.mdc; \
		echo "  Rule $$s → copied"; \
	done

# --- Convenience -----------------------------------------------------------

setup-claude: install configure-claude
setup-cursor: install configure-cursor
