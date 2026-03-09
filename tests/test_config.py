from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from review_pilot.lib.config import _load_pricing, DEFAULT_PRICING


def test_load_pricing_returns_builtin_defaults() -> None:
    pricing = _load_pricing()
    assert "gpt-4o" in pricing
    assert pricing["gpt-4o"] == (2.50, 10.00)


def test_load_pricing_from_json_file(tmp_path: Path) -> None:
    pricing_file = tmp_path / "pricing.json"
    pricing_file.write_text(json.dumps({
        "gpt-4o": {"input": 3.00, "output": 12.00},
        "my-custom-model": {"input": 1.00, "output": 4.00},
    }))

    with patch.dict("os.environ", {"MODEL_PRICING_FILE": str(pricing_file)}):
        pricing = _load_pricing()

    assert pricing["gpt-4o"] == (3.00, 12.00)
    assert pricing["my-custom-model"] == (1.00, 4.00)
    # Other built-in models still present
    assert "o3" in pricing


def test_load_pricing_file_missing_is_silent() -> None:
    with patch.dict("os.environ", {"MODEL_PRICING_FILE": "/nonexistent/pricing.json"}):
        pricing = _load_pricing()
    # Should fall back to built-in defaults without error
    assert "gpt-4o" in pricing


def test_load_pricing_file_invalid_json_is_silent(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("not valid json{{{")

    with patch.dict("os.environ", {"MODEL_PRICING_FILE": str(bad_file)}):
        pricing = _load_pricing()
    assert "gpt-4o" in pricing


def test_load_pricing_env_override() -> None:
    with patch.dict("os.environ", {
        "MODEL_PRICING_INPUT": "5.00",
        "MODEL_PRICING_OUTPUT": "20.00",
    }):
        pricing = _load_pricing()

    from review_pilot.lib.config import get_config
    assert pricing[get_config().model] == (5.00, 20.00)


def test_load_pricing_env_override_invalid_is_silent() -> None:
    with patch.dict("os.environ", {
        "MODEL_PRICING_INPUT": "not-a-number",
        "MODEL_PRICING_OUTPUT": "20.00",
    }):
        pricing = _load_pricing()
    # Should not crash, falls back to built-in
    assert "gpt-4o" in pricing
