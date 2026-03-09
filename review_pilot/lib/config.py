from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_CONFIG_FILE = _PROJECT_ROOT / "config.yaml"
_DEFAULT_PRICING_FILE = _PROJECT_ROOT / "pricing.json"

# Hard limits (not user-configurable)
MAX_CONTEXT_CHARS = 32_000
MAX_FILE_CHARS = 4_000
MAX_DEP_FILE_CHARS = 2_000
MAX_CHANGED_FILES = 20
MAX_DEP_FILES = 15
MAX_SEMANTIC_CONTEXT_CHARS = 8_000
DEFAULT_SEMANTIC_TOP_K = 20
MAX_REVIEW_FINDINGS = 10

# Defaults
_DEFAULT_MODEL = "gpt-5.3-codex"
_DEFAULT_REVIEW_PASSES = 3
_DEFAULT_ENABLE_VALIDATOR = True


@dataclass
class ReviewConfig:
    model: str = _DEFAULT_MODEL
    review_passes: int = _DEFAULT_REVIEW_PASSES
    enable_validator_pass: bool = _DEFAULT_ENABLE_VALIDATOR
    ck_bin: str = ""


def _detect_ck_bin() -> str:
    """Auto-detect ck binary from PATH."""
    path = shutil.which("ck")
    return path or ""


def get_config() -> ReviewConfig:
    """Load config from config.yaml on each call. Falls back to defaults."""
    cfg = ReviewConfig()
    cfg.ck_bin = _detect_ck_bin()

    try:
        with open(_CONFIG_FILE) as f:
            data = yaml.safe_load(f)
        if not isinstance(data, dict):
            return cfg
    except (OSError, yaml.YAMLError):
        return cfg

    if "model" in data and isinstance(data["model"], str):
        cfg.model = data["model"].strip() or _DEFAULT_MODEL

    if "review_passes" in data:
        try:
            cfg.review_passes = max(1, int(data["review_passes"]))
        except (ValueError, TypeError):
            pass

    if "ck_bin" in data and isinstance(data["ck_bin"], str) and data["ck_bin"].strip():
        cfg.ck_bin = data["ck_bin"].strip()

    if "enable_validator_pass" in data:
        val = data["enable_validator_pass"]
        if isinstance(val, bool):
            cfg.enable_validator_pass = val
        elif isinstance(val, str):
            cfg.enable_validator_pass = val.strip().lower() in {"1", "true", "yes", "on"}

    return cfg


# Pricing per 1M tokens: (input_cost, output_cost) in USD.
_BUILTIN_PRICING: dict[str, tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4.5-preview": (75.00, 150.00),
    "o3": (2.00, 8.00),
    "o3-mini": (1.10, 4.40),
    "o3-pro": (20.00, 80.00),
    "o4-mini": (1.10, 4.40),
    "gpt-5.3-codex": (2.00, 8.00),
}
DEFAULT_PRICING: tuple[float, float] = (2.00, 8.00)


def _load_pricing() -> dict[str, tuple[float, float]]:
    """Load model pricing from built-in defaults, then overlay file and env overrides."""
    pricing = dict(_BUILTIN_PRICING)

    pricing_file = (os.environ.get("MODEL_PRICING_FILE") or "").strip() or str(_DEFAULT_PRICING_FILE)
    if pricing_file:
        try:
            with open(pricing_file) as f:
                data = json.load(f)
            for model, costs in data.items():
                if isinstance(costs, dict) and "input" in costs and "output" in costs:
                    pricing[model] = (float(costs["input"]), float(costs["output"]))
                elif isinstance(costs, (list, tuple)) and len(costs) == 2:
                    pricing[model] = (float(costs[0]), float(costs[1]))
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    env_input = (os.environ.get("MODEL_PRICING_INPUT") or "").strip()
    env_output = (os.environ.get("MODEL_PRICING_OUTPUT") or "").strip()
    if env_input and env_output:
        cfg = get_config()
        try:
            pricing[cfg.model] = (float(env_input), float(env_output))
        except ValueError:
            pass

    return pricing


MODEL_PRICING: dict[str, tuple[float, float]] = _load_pricing()
