"""Token usage tracking for SpecWise AI graph runs.

Token usage is returned by each node as rows in the graph state
(``token_usage``), so every run, and every user session, has its own report.
There is no module-level storage shared between runs.
"""

from typing import Any, Dict, Iterable, List

from src.app_logging import get_logger, log_event

logger = get_logger(__name__)


def extract_usage(response: Any) -> Dict[str, int]:
    """
    Extracts token usage from LangChain AIMessage response.
    Handles both usage_metadata and response_metadata formats.
    """

    usage = {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "cached_tokens": 0,
    }

    if response is None:
        return usage

    usage_metadata = getattr(response, "usage_metadata", None)

    if usage_metadata:
        usage["input_tokens"] = usage_metadata.get("input_tokens", 0)
        usage["output_tokens"] = usage_metadata.get("output_tokens", 0)
        usage["total_tokens"] = usage_metadata.get("total_tokens", 0)
        input_details = usage_metadata.get("input_token_details", {}) or {}
        usage["cached_tokens"] = input_details.get("cache_read", 0) or 0
        return usage

    response_metadata = getattr(response, "response_metadata", {}) or {}
    token_usage = response_metadata.get("token_usage", {}) or {}

    usage["input_tokens"] = token_usage.get("prompt_tokens", 0)
    usage["output_tokens"] = token_usage.get("completion_tokens", 0)
    usage["total_tokens"] = token_usage.get("total_tokens", 0)

    prompt_details = token_usage.get("prompt_tokens_details", {}) or {}
    usage["cached_tokens"] = prompt_details.get("cached_tokens", 0)

    return usage


def build_token_row(node_name: str, response: Any, attempt: int = 1) -> Dict[str, Any]:
    """Build one token usage row for an LLM call and log it."""

    usage = extract_usage(response)

    token_row = {
        "node": node_name,
        "attempt": attempt,
        "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"],
        "total_tokens": usage["total_tokens"],
        "cached_tokens": usage["cached_tokens"],
    }

    log_event(logger, "token_usage_recorded", **token_row)
    return token_row


def summarize_token_usage(rows: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    """Sum token usage rows for a run."""

    rows = list(rows or [])
    return {
        "input_tokens": sum(row.get("input_tokens", 0) for row in rows),
        "output_tokens": sum(row.get("output_tokens", 0) for row in rows),
        "total_tokens": sum(row.get("total_tokens", 0) for row in rows),
        "cached_tokens": sum(row.get("cached_tokens", 0) for row in rows),
        "llm_calls": len(rows),
    }


def log_token_report(rows: List[Dict[str, Any]]) -> None:
    """Log the token usage summary for a graph run."""

    if not rows:
        log_event(logger, "token_report_empty")
        return

    log_event(logger, "token_report_summary", **summarize_token_usage(rows))
