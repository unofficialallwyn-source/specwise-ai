"""Node-level tests: retries, id hygiene, limits and input validation."""

import pytest

from src import nodes
from src.exceptions import InputValidationError, LLMInvocationError, LLMResponseParseError
from src.models import RolesResult


def test_single_retry_layer_retries_provider_errors(fake_llm, monkeypatch):
    monkeypatch.setenv("SPECWISE_LLM_MAX_RETRIES", "2")
    fake_llm.failures = {"role_identifier": ["error", "error"]}

    result = nodes.role_identifier({"feature_summary": "x", "functional_requirements": []})

    assert result["identified_roles"] == ["customer", "admin"]
    assert fake_llm.calls.count("role_identifier") == 3


def test_provider_errors_stop_after_configured_attempts(fake_llm, monkeypatch):
    monkeypatch.setenv("SPECWISE_LLM_MAX_RETRIES", "2")
    fake_llm.failures = {"role_identifier": ["error"] * 10}

    with pytest.raises(LLMInvocationError):
        nodes.role_identifier({"feature_summary": "x", "functional_requirements": []})

    # max_retries=2 means 3 attempts in total, never more.
    assert fake_llm.calls.count("role_identifier") == 3


@pytest.mark.parametrize("structured_mode", ["on", "off"])
@pytest.mark.parametrize("failure", ["bad_json", "bad_schema"])
def test_invalid_output_is_retried_then_raises_parse_error(fake_llm, monkeypatch, structured_mode, failure):
    monkeypatch.setenv("SPECWISE_STRUCTURED_OUTPUT", structured_mode)
    monkeypatch.setenv("SPECWISE_LLM_MAX_RETRIES", "1")
    fake_llm.failures = {"role_identifier": [failure] * 5}

    with pytest.raises(LLMResponseParseError):
        nodes.role_identifier({"feature_summary": "x", "functional_requirements": []})

    assert fake_llm.calls.count("role_identifier") == 2


def test_invalid_output_recovers_on_retry_and_counts_tokens(fake_llm, monkeypatch):
    monkeypatch.setenv("SPECWISE_STRUCTURED_OUTPUT", "off")
    fake_llm.failures = {"role_identifier": ["bad_schema"]}

    result, token_rows = nodes.invoke_llm_structured("role_identifier", "task", {}, RolesResult)

    assert result.identified_roles == ["customer", "admin"]
    # Both the failed and the successful attempt used tokens.
    assert [row["attempt"] for row in token_rows] == [1, 2]


def test_limits_are_enforced_even_if_llm_returns_more(fake_llm, monkeypatch):
    monkeypatch.setenv("SPECWISE_MAX_AC_PER_STORY", "1")
    monkeypatch.setenv("SPECWISE_MAX_USER_STORIES", "2")
    state = {
        "epics": [{"id": "EP-1", "title": "Booking", "requirement_ids": []}],
        "identified_roles": ["customer"],
        "functional_requirements": [],
    }

    stories = nodes.user_story_generator(state)["user_stories"]
    assert [story["id"] for story in stories] == ["US-1", "US-2"]

    state["user_stories"] = stories
    criteria = nodes.acceptance_criteria_generator(state)["acceptance_criteria"]
    assert all(len(entry["criteria"]) <= 1 for entry in criteria)


def test_unknown_epic_id_is_blanked_for_quality_report(fake_llm):
    state = {
        "epics": [{"id": "EP-1", "title": "Booking", "requirement_ids": []}],
        "identified_roles": ["customer", "admin"],
        "functional_requirements": [],
    }

    stories = nodes.user_story_generator(state)["user_stories"]

    # The fake returns EP-2 for US-3, which is not in the input.
    assert stories[2]["epic_id"] == ""


def test_requirement_intake_rejects_empty_input():
    with pytest.raises(InputValidationError):
        nodes.requirement_intake({"raw_requirement": "   "})


def test_requirement_intake_rejects_input_over_limit(monkeypatch):
    monkeypatch.setenv("SPECWISE_MAX_INPUT_CHARS", "20")

    with pytest.raises(InputValidationError) as error:
        nodes.requirement_intake({"raw_requirement": "x" * 21})

    assert "20" in error.value.user_message


def test_requirement_intake_trims_and_accepts_valid_input():
    assert nodes.requirement_intake({"raw_requirement": "  Build it  "}) == {"raw_requirement": "Build it"}


def test_prompt_contains_step_marker_and_compact_input():
    prompt = nodes.build_prompt("epic_generator", "Do it", {"a": [1, 2]})

    assert "Step: epic_generator" in prompt
    assert '{"a":[1,2]}' in prompt
