"""Tests for token usage logging."""

from src import token_logger


class UsageMetadataResponse:
    usage_metadata = {
        "input_tokens": 10,
        "output_tokens": 5,
        "total_tokens": 15,
    }


class ResponseMetadataResponse:
    usage_metadata = None
    response_metadata = {
        "token_usage": {
            "prompt_tokens": 20,
            "completion_tokens": 8,
            "total_tokens": 28,
            "prompt_tokens_details": {
                "cached_tokens": 4,
            },
        }
    }


def test_extract_usage_from_usage_metadata():
    usage = token_logger.extract_usage(UsageMetadataResponse())

    assert usage["input_tokens"] == 10
    assert usage["output_tokens"] == 5
    assert usage["total_tokens"] == 15
    assert usage["cached_tokens"] == 0


def test_extract_usage_from_response_metadata():
    usage = token_logger.extract_usage(ResponseMetadataResponse())

    assert usage["input_tokens"] == 20
    assert usage["output_tokens"] == 8
    assert usage["total_tokens"] == 28
    assert usage["cached_tokens"] == 4


def test_build_token_row_includes_node_and_attempt():
    row = token_logger.build_token_row("test_node", ResponseMetadataResponse(), attempt=2)

    assert row == {
        "node": "test_node",
        "attempt": 2,
        "input_tokens": 20,
        "output_tokens": 8,
        "total_tokens": 28,
        "cached_tokens": 4,
    }


def test_extract_usage_handles_missing_response():
    assert token_logger.extract_usage(None)["total_tokens"] == 0


def test_summarize_token_usage_sums_rows():
    rows = [
        token_logger.build_token_row("a", UsageMetadataResponse()),
        token_logger.build_token_row("b", ResponseMetadataResponse()),
    ]

    summary = token_logger.summarize_token_usage(rows)

    assert summary == {
        "input_tokens": 30,
        "output_tokens": 13,
        "total_tokens": 43,
        "cached_tokens": 4,
        "llm_calls": 2,
    }


def test_no_module_level_token_storage():
    """Token usage must live in each run's state, not in shared module state."""
    assert not hasattr(token_logger, "TOKEN_USAGE_LOG")
