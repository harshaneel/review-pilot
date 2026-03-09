from __future__ import annotations

from unittest.mock import MagicMock, patch

from review_pilot.lib.review import (
    TokenUsage,
    _call_openai,
    _consolidate_reviews,
    _extract_usage,
    _shuffle_diff_for_pass,
    _split_diff_sections,
    run_review_pipeline,
)

SAMPLE_DIFF = (
    "diff --git a/foo.py b/foo.py\n"
    "--- a/foo.py\n"
    "+++ b/foo.py\n"
    "@@ -1 +1 @@\n"
    "-old\n"
    "+new\n"
    "diff --git a/bar.py b/bar.py\n"
    "--- a/bar.py\n"
    "+++ b/bar.py\n"
    "@@ -1 +1 @@\n"
    "-old\n"
    "+new\n"
    "diff --git a/baz.py b/baz.py\n"
    "--- a/baz.py\n"
    "+++ b/baz.py\n"
    "@@ -1 +1 @@\n"
    "-old\n"
    "+new\n"
)


def test_split_diff_sections() -> None:
    sections = _split_diff_sections(SAMPLE_DIFF)
    assert len(sections) == 3
    assert all(s.startswith("diff --git") for s in sections)


def test_split_diff_empty() -> None:
    assert _split_diff_sections("") == []
    assert _split_diff_sections("   ") == []


def test_split_diff_no_git_marker() -> None:
    plain = "just some text\nno diff here\n"
    sections = _split_diff_sections(plain)
    assert sections == [plain]


def test_shuffle_preserves_all_sections() -> None:
    shuffled = _shuffle_diff_for_pass(SAMPLE_DIFF, 1)
    for filename in ["foo.py", "bar.py", "baz.py"]:
        assert filename in shuffled


def test_shuffle_varies_by_pass_index() -> None:
    results = set()
    for i in range(10):
        shuffled = _shuffle_diff_for_pass(SAMPLE_DIFF, i)
        # Extract file order
        order = tuple(
            s.split("a/")[1].split(" ")[0]
            for s in _split_diff_sections(shuffled)
        )
        results.add(order)
    # With 3 files and 10 passes, we should see at least 2 different orderings
    assert len(results) >= 2


def test_shuffle_small_diff_unchanged() -> None:
    small = "diff --git a/only.py b/only.py\n+change\n"
    assert _shuffle_diff_for_pass(small, 1) == small


@patch("review_pilot.lib.review.OpenAI")
def test_call_openai_responses_api(mock_openai_cls: MagicMock) -> None:
    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_response = MagicMock()
    mock_response.output_text = "No significant issues found."
    mock_response.usage = MagicMock(input_tokens=500, output_tokens=200)
    mock_client.responses.create.return_value = mock_response

    usage = TokenUsage()
    result = _call_openai("diff", "context", "test-model", usage)
    assert result == "No significant issues found."
    assert usage.input_tokens == 500
    assert usage.output_tokens == 200
    assert usage.api_calls == 1


@patch("review_pilot.lib.review.OpenAI")
def test_call_openai_falls_back_to_chat(mock_openai_cls: MagicMock) -> None:
    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.responses.create.side_effect = Exception("not supported")

    mock_message = MagicMock()
    mock_message.content = "Fallback review."
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_chat_response = MagicMock(choices=[mock_choice])
    mock_chat_response.usage = MagicMock(
        input_tokens=0, output_tokens=0, prompt_tokens=400, completion_tokens=150,
    )
    mock_client.chat.completions.create.return_value = mock_chat_response

    usage = TokenUsage()
    result = _call_openai("diff", "context", "test-model", usage)
    assert "Fallback review." in result
    assert "(Note: primary API failed" in result
    assert usage.input_tokens == 400
    assert usage.output_tokens == 150


def test_call_openai_without_usage_tracking() -> None:
    """Passing usage=None should not crash."""
    with patch("review_pilot.lib.review.OpenAI") as mock_cls:
        mock_client = MagicMock()
        mock_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.output_text = "review"
        mock_response.usage = MagicMock(input_tokens=100, output_tokens=50)
        mock_client.responses.create.return_value = mock_response
        result = _call_openai("diff", "context", "model", None)
        assert result == "review"


def test_token_usage_cost() -> None:
    usage = TokenUsage(input_tokens=1_000_000, output_tokens=500_000)
    usage.api_calls = 1
    # gpt-4o: $2.50/1M input, $10.00/1M output
    cost = usage.cost("gpt-4o")
    assert abs(cost - 7.50) < 0.01  # 2.50 + 5.00


def test_token_usage_cost_unknown_model() -> None:
    usage = TokenUsage(input_tokens=1_000_000, output_tokens=1_000_000)
    cost = usage.cost("unknown-model-xyz")
    # Falls back to DEFAULT_PRICING (2.00, 8.00)
    assert abs(cost - 10.00) < 0.01


def test_token_usage_summary() -> None:
    usage = TokenUsage(input_tokens=1500, output_tokens=300, api_calls=1)
    summary = usage.summary("gpt-4o")
    assert "1,500 input" in summary
    assert "300 output" in summary
    assert "gpt-4o" in summary
    assert "$" in summary


def test_extract_usage_responses_api() -> None:
    mock = MagicMock()
    mock.usage.input_tokens = 100
    mock.usage.output_tokens = 50
    assert _extract_usage(mock) == (100, 50)


def test_extract_usage_chat_api() -> None:
    mock = MagicMock()
    mock.usage.input_tokens = 0
    mock.usage.output_tokens = 0
    mock.usage.prompt_tokens = 200
    mock.usage.completion_tokens = 80
    assert _extract_usage(mock) == (200, 80)


def test_extract_usage_missing() -> None:
    mock = MagicMock(spec=[])  # no usage attr
    assert _extract_usage(mock) == (0, 0)


@patch("review_pilot.lib.review._call_openai", return_value="Finding: bug in foo.py")
@patch("review_pilot.lib.review.get_config")
def test_run_pipeline_single_pass(mock_cfg: MagicMock, mock_call: MagicMock) -> None:
    mock_cfg.return_value = MagicMock(review_passes=1, enable_validator_pass=False)
    result = run_review_pipeline("diff", "context", "model")
    assert "bug in foo.py" in result
    assert "Review Summary" in result
    mock_call.assert_called_once()


@patch("review_pilot.lib.review._consolidate_reviews", return_value="Consolidated findings.")
@patch("review_pilot.lib.review._call_openai", return_value="Pass finding.")
@patch("review_pilot.lib.review.get_config")
def test_run_pipeline_multi_pass_with_validator(
    mock_cfg: MagicMock, mock_call: MagicMock, mock_consolidate: MagicMock
) -> None:
    mock_cfg.return_value = MagicMock(review_passes=3, enable_validator_pass=True)
    result = run_review_pipeline("diff", "context", "model")
    assert "Consolidated findings." in result
    assert "Review Summary" in result
    assert mock_call.call_count == 3
    mock_consolidate.assert_called_once()


@patch("review_pilot.lib.review._call_openai", return_value="First pass only.")
@patch("review_pilot.lib.review.get_config")
def test_run_pipeline_multi_pass_no_validator(mock_cfg: MagicMock, mock_call: MagicMock) -> None:
    mock_cfg.return_value = MagicMock(review_passes=2, enable_validator_pass=False)
    result = run_review_pipeline("diff", "context", "model")
    assert "First pass only." in result
    assert "Review Summary" in result
    assert mock_call.call_count == 2
