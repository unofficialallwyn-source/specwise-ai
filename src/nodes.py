"""LangGraph node definitions for SpecWise AI."""

import logging
from time import perf_counter
from typing import Any, Dict, List, Tuple, Type, TypeVar

from pydantic import BaseModel, ValidationError

from src.app_logging import get_logger, log_event
from src.config import get_config
from src.exceptions import (
    ConfigurationError,
    InputValidationError,
    LLMInvocationError,
    LLMResponseParseError,
)
from src.llm_config import COMMON_SYSTEM_INSTRUCTION, get_llm
from src.models import (
    AcceptanceCriteriaResult,
    EpicsResult,
    ExtractionResult,
    OpenQuestionsResult,
    RiskAssumptionResult,
    RolesResult,
    TestScenariosResult,
    UserStoriesResult,
)
from src.state import AgentState
from src.token_logger import build_token_row
from src.utils import compact_json, get_state_text, safe_json_parse, story_sentence

logger = get_logger(__name__)
_llm = None

ModelT = TypeVar("ModelT", bound=BaseModel)


def get_llm_client():
    """Create the LLM client lazily so app import does not fail without configuration."""
    global _llm

    if _llm is None:
        _llm = get_llm()

    return _llm


def reset_llm_client() -> None:
    """Drop the cached LLM client, for example after configuration changes."""
    global _llm
    _llm = None


def build_prompt(node_name: str, task_instruction: str, input_payload: Dict[str, Any]) -> str:
    return f"""
{COMMON_SYSTEM_INSTRUCTION}

Step: {node_name}

Task:
{task_instruction}

Input:
{compact_json(input_payload)}
"""


def _invoke_structured(client: Any, prompt: str, schema: Type[ModelT]) -> Tuple[ModelT, Any]:
    """Use the provider's native structured output (tool calling)."""
    runnable = client.with_structured_output(schema, method="function_calling", include_raw=True)
    output = runnable.invoke(prompt)
    raw = output.get("raw")
    parsed = output.get("parsed")

    if output.get("parsing_error") is not None or parsed is None:
        raise LLMResponseParseError(
            f"Structured output could not be parsed: {output.get('parsing_error')}",
            user_message="The AI response could not be parsed correctly. Please try again.",
        )

    if not isinstance(parsed, schema):
        parsed = schema.model_validate(parsed)

    return parsed, raw


def _invoke_json(client: Any, prompt: str, schema: Type[ModelT]) -> Tuple[ModelT, Any]:
    """Ask for JSON in the prompt, then parse and validate it against the schema."""
    response = client.invoke(prompt)
    data = safe_json_parse(response.content)

    try:
        return schema.model_validate(data), response
    except ValidationError as error:
        # Attach the response so its token usage can still be recorded.
        parse_error = LLMResponseParseError(
            f"LLM response did not match the {schema.__name__} schema: {error}",
            user_message="The AI response was incomplete. Please try again.",
        )
        parse_error.response = response
        raise parse_error from error


def invoke_llm_structured(
    node_name: str,
    task_instruction: str,
    input_payload: Dict[str, Any],
    schema: Type[ModelT],
) -> Tuple[ModelT, List[Dict[str, Any]]]:
    """
    Invoke the LLM and return a validated pydantic object plus token usage rows.

    This is the only retry layer: the LLM client itself is created with
    max_retries=0. Both provider failures and invalid output are retried.
    """
    config = get_config()
    max_attempts = max(1, config.llm_max_retries + 1)
    prompt = build_prompt(node_name, task_instruction, input_payload)
    use_structured_output = config.use_structured_output
    token_rows: List[Dict[str, Any]] = []
    last_error: Exception = None

    for attempt in range(1, max_attempts + 1):
        start_time = perf_counter()
        log_event(logger, "node_execution_started", node=node_name, attempt=attempt, max_attempts=max_attempts)

        try:
            client = get_llm_client()

            if use_structured_output:
                result, raw_response = _invoke_structured(client, prompt, schema)
            else:
                result, raw_response = _invoke_json(client, prompt, schema)

            token_rows.append(build_token_row(node_name, raw_response, attempt))
            duration_ms = round((perf_counter() - start_time) * 1000, 2)
            log_event(logger, "node_execution_completed", node=node_name, attempt=attempt, duration_ms=duration_ms)

            return result, token_rows
        except ConfigurationError:
            raise
        except (LLMResponseParseError, ValidationError) as error:
            last_error = error
            failed_response = getattr(error, "response", None)
            if failed_response is not None:
                token_rows.append(build_token_row(node_name, failed_response, attempt))

            log_event(
                logger,
                "node_json_parse_failed",
                level=logging.WARNING,
                node=node_name,
                attempt=attempt,
                duration_ms=round((perf_counter() - start_time) * 1000, 2),
                error_message=str(error),
            )
        except Exception as error:
            last_error = error
            log_event(
                logger,
                "node_execution_failed",
                level=logging.ERROR,
                node=node_name,
                attempt=attempt,
                duration_ms=round((perf_counter() - start_time) * 1000, 2),
                error_type=type(error).__name__,
                error_message=str(error),
            )

    if isinstance(last_error, LLMResponseParseError):
        raise last_error

    if isinstance(last_error, ValidationError):
        raise LLMResponseParseError(
            f"LLM node '{node_name}' returned invalid output after {max_attempts} attempts: {last_error}",
            user_message="The AI response was incomplete. Please try again.",
        ) from last_error

    raise LLMInvocationError(
        f"LLM node '{node_name}' failed after {max_attempts} attempts: {last_error}",
        user_message=(
            "SpecWise AI could not complete the AI generation step. "
            "Please try again in a moment."
        ),
    ) from last_error


# ---------------------------------------------------------------------------
# Helpers for keeping ids consistent between steps
# ---------------------------------------------------------------------------


def _clean_strings(values: List[str], limit: int) -> List[str]:
    cleaned = [str(value).strip() for value in values or [] if str(value).strip()]
    return cleaned[: max(0, limit)]


def _known(ids: List[str], allowed: set) -> List[str]:
    """Keep only ids that exist, without duplicates, preserving order."""
    seen = []
    for item_id in ids or []:
        item_id = str(item_id).strip()
        if item_id in allowed and item_id not in seen:
            seen.append(item_id)
    return seen


def _story_inputs(spec_state: AgentState) -> List[Dict[str, str]]:
    return [
        {"id": story["id"], "story": story_sentence(story)}
        for story in spec_state.get("user_stories", [])
    ]


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


def requirement_intake(spec_state: AgentState) -> dict:
    """Non-LLM node that validates and keeps the user-provided requirement."""
    config = get_config()
    raw_requirement = get_state_text(spec_state.get("raw_requirement", "")).strip()

    if not raw_requirement:
        raise InputValidationError(
            "Empty requirement received.",
            user_message="Please enter a requirement before generating the document.",
        )

    if len(raw_requirement) > config.max_input_chars:
        raise InputValidationError(
            f"Requirement has {len(raw_requirement)} characters; limit is {config.max_input_chars}.",
            user_message=(
                f"The requirement is too long ({len(raw_requirement):,} characters). "
                f"Please shorten it to {config.max_input_chars:,} characters or fewer."
            ),
        )

    log_event(logger, "requirement_received", character_count=len(raw_requirement))

    return {
        "raw_requirement": raw_requirement,
    }


def requirement_extractor(spec_state: AgentState) -> dict:
    """Extract feature summary, functional requirements, and non-functional requirements."""
    config = get_config()

    task_instruction = f"""
Extract requirement details.

Return this JSON object:
{{
  "feature_summary": "one concise paragraph",
  "functional_requirements": [{{"id": "FR-1", "text": "specific functional requirement"}}],
  "non_functional_requirements": [{{"id": "NFR-1", "text": "relevant non-functional requirement"}}]
}}

Limits:
- functional_requirements: maximum {config.max_functional_requirements}
- non_functional_requirements: maximum {config.max_non_functional_requirements}
"""

    result, token_rows = invoke_llm_structured(
        node_name="requirement_extractor",
        task_instruction=task_instruction,
        input_payload={"raw_requirement": get_state_text(spec_state.get("raw_requirement", ""))},
        schema=ExtractionResult,
    )

    functional_texts = _clean_strings(
        [item.text for item in result.functional_requirements], config.max_functional_requirements
    )
    non_functional_texts = _clean_strings(
        [item.text for item in result.non_functional_requirements], config.max_non_functional_requirements
    )
    functional = [{"id": f"FR-{index}", "text": text} for index, text in enumerate(functional_texts, start=1)]
    non_functional = [
        {"id": f"NFR-{index}", "text": text} for index, text in enumerate(non_functional_texts, start=1)
    ]

    return {
        "feature_summary": result.feature_summary.strip(),
        "functional_requirements": functional,
        "non_functional_requirements": non_functional,
        "token_usage": token_rows,
    }


def role_identifier(spec_state: AgentState) -> dict:
    """Identify user roles from extracted requirements."""
    config = get_config()

    task_instruction = f"""
Identify user roles from the requirement.

Return this JSON object:
{{
  "identified_roles": ["role"]
}}

Rules:
- Use simple role names such as user, admin, customer, support agent.
- Do not invent unnecessary roles.

Limits:
- identified_roles: maximum {config.max_roles}
"""

    result, token_rows = invoke_llm_structured(
        node_name="role_identifier",
        task_instruction=task_instruction,
        input_payload={
            "feature_summary": spec_state.get("feature_summary", ""),
            "functional_requirements": spec_state.get("functional_requirements", []),
        },
        schema=RolesResult,
    )

    return {
        "identified_roles": _clean_strings(result.identified_roles, config.max_roles),
        "token_usage": token_rows,
    }


def epic_generator(spec_state: AgentState) -> dict:
    """Generate epics linked to the functional requirements they cover."""
    config = get_config()
    requirements = spec_state.get("functional_requirements", [])
    requirement_ids = {item["id"] for item in requirements}

    task_instruction = f"""
Generate high-level product epics.

Return this JSON object:
{{
  "epics": [{{"id": "EP-1", "title": "short epic title", "requirement_ids": ["FR-1"]}}]
}}

Rules:
- Group related requirements together.
- Every functional requirement id should appear in at least one epic.
- Use only requirement ids from the input.
- Keep each epic short and clear.
- Do not add features not present in the input.

Limits:
- epics: maximum {config.max_epics}
"""

    result, token_rows = invoke_llm_structured(
        node_name="epic_generator",
        task_instruction=task_instruction,
        input_payload={
            "functional_requirements": requirements,
            "identified_roles": spec_state.get("identified_roles", []),
        },
        schema=EpicsResult,
    )

    valid_epics = [epic for epic in result.epics if epic.title.strip()][: config.max_epics]
    epics = [
        {
            "id": f"EP-{index}",
            "title": epic.title.strip(),
            "requirement_ids": _known(epic.requirement_ids, requirement_ids),
        }
        for index, epic in enumerate(valid_epics, start=1)
    ]

    return {
        "epics": epics,
        "token_usage": token_rows,
    }


def user_story_generator(spec_state: AgentState) -> dict:
    """Generate user stories, each linked to an epic."""
    config = get_config()
    epics = spec_state.get("epics", [])
    epic_ids = {epic["id"] for epic in epics}

    task_instruction = f"""
Generate user stories.

Return this JSON object:
{{
  "user_stories": [
    {{"id": "US-1", "epic_id": "EP-1", "role": "role", "want": "capability", "benefit": "benefit"}}
  ]
}}

Rules:
- Each story reads as: As a <role>, I want <want> so that <benefit>.
- epic_id must be one of the epic ids in the input.
- Cover every epic with at least one story where possible.
- Use only the provided epics, roles, and requirements.
- Do not create unrelated user stories.

Limits:
- user_stories: maximum {config.max_user_stories}
"""

    result, token_rows = invoke_llm_structured(
        node_name="user_story_generator",
        task_instruction=task_instruction,
        input_payload={
            "epics": [{"id": epic["id"], "title": epic["title"]} for epic in epics],
            "identified_roles": spec_state.get("identified_roles", []),
            "functional_requirements": spec_state.get("functional_requirements", []),
        },
        schema=UserStoriesResult,
    )

    stories = []
    for story in result.user_stories:
        if len(stories) >= config.max_user_stories:
            break
        if not story.want.strip():
            continue
        epic_id = story.epic_id.strip()
        stories.append(
            {
                "id": f"US-{len(stories) + 1}",
                # An unknown epic id is blanked so the quality report flags it.
                "epic_id": epic_id if epic_id in epic_ids else "",
                "role": story.role.strip(),
                "want": story.want.strip(),
                "benefit": story.benefit.strip(),
            }
        )

    return {
        "user_stories": stories,
        "token_usage": token_rows,
    }


def acceptance_criteria_generator(spec_state: AgentState) -> dict:
    """Generate acceptance criteria for each user story."""
    config = get_config()
    stories = spec_state.get("user_stories", [])
    story_order = [story["id"] for story in stories]
    limit = config.max_acceptance_criteria_per_story

    task_instruction = f"""
Generate acceptance criteria for every user story.

Return this JSON object:
{{
  "acceptance_criteria": [
    {{"story_id": "US-1", "criteria": ["Given ..., when ..., then ..."]}}
  ]
}}

Rules:
- Return one entry for every user story in the input, using its id.
- Prefer Given/When/Then style.
- Keep each criterion testable.
- Use only the provided user stories.

Limits:
- criteria per story: maximum {limit}
"""

    result, token_rows = invoke_llm_structured(
        node_name="acceptance_criteria_generator",
        task_instruction=task_instruction,
        input_payload={"user_stories": _story_inputs(spec_state)},
        schema=AcceptanceCriteriaResult,
    )

    criteria_by_story: Dict[str, List[str]] = {}
    for entry in result.acceptance_criteria:
        story_id = entry.story_id.strip()
        if story_id in story_order:
            criteria_by_story.setdefault(story_id, []).extend(entry.criteria)

    acceptance_criteria = [
        {"story_id": story_id, "criteria": _clean_strings(criteria_by_story[story_id], limit)}
        for story_id in story_order
        if story_id in criteria_by_story
    ]

    return {
        "acceptance_criteria": acceptance_criteria,
        "token_usage": token_rows,
    }


def gap_detector(spec_state: AgentState) -> dict:
    """Identify open questions and missing requirement details."""
    config = get_config()

    task_instruction = f"""
Identify open questions for the Product Owner or client.

Return this JSON object:
{{
  "open_questions": ["question"]
}}

Rules:
- Questions should be practical and useful for requirement clarification.
- Do not ask questions already answered by the input.

Limits:
- open_questions: maximum {config.max_open_questions}
"""

    result, token_rows = invoke_llm_structured(
        node_name="gap_detector",
        task_instruction=task_instruction,
        input_payload={
            "raw_requirement": get_state_text(spec_state.get("raw_requirement", "")),
            "functional_requirements": spec_state.get("functional_requirements", []),
        },
        schema=OpenQuestionsResult,
    )

    return {
        "open_questions": _clean_strings(result.open_questions, config.max_open_questions),
        "token_usage": token_rows,
    }


def risk_assumption_analyzer(spec_state: AgentState) -> dict:
    """Identify assumptions, risks, and dependencies."""
    config = get_config()

    task_instruction = f"""
Identify assumptions, risks, and dependencies.

Return this JSON object:
{{
  "assumptions": ["assumption"],
  "risks": ["risk"],
  "dependencies": ["dependency"]
}}

Rules:
- Keep items specific to the provided requirements.
- Do not include unrelated business or technical items.

Limits:
- assumptions: maximum {config.max_assumptions}
- risks: maximum {config.max_risks}
- dependencies: maximum {config.max_dependencies}
"""

    result, token_rows = invoke_llm_structured(
        node_name="risk_assumption_analyzer",
        task_instruction=task_instruction,
        input_payload={
            "functional_requirements": spec_state.get("functional_requirements", []),
            "non_functional_requirements": spec_state.get("non_functional_requirements", []),
        },
        schema=RiskAssumptionResult,
    )

    return {
        "assumptions": _clean_strings(result.assumptions, config.max_assumptions),
        "risks": _clean_strings(result.risks, config.max_risks),
        "dependencies": _clean_strings(result.dependencies, config.max_dependencies),
        "token_usage": token_rows,
    }


def test_scenario_generator(spec_state: AgentState) -> dict:
    """Generate test scenarios linked to the user stories they cover."""
    config = get_config()
    story_ids = {story["id"] for story in spec_state.get("user_stories", [])}

    task_instruction = f"""
Generate high-level test scenarios.

Return this JSON object:
{{
  "test_scenarios": [{{"id": "TS-1", "title": "what is tested", "story_ids": ["US-1"]}}]
}}

Rules:
- Each scenario should be clear and testable.
- story_ids must reference user story ids from the input.
- Cover every user story with at least one scenario where possible.
- Use only the provided user stories and acceptance criteria.

Limits:
- test_scenarios: maximum {config.max_test_scenarios}
"""

    result, token_rows = invoke_llm_structured(
        node_name="test_scenario_generator",
        task_instruction=task_instruction,
        input_payload={
            "user_stories": _story_inputs(spec_state),
            "acceptance_criteria": spec_state.get("acceptance_criteria", []),
        },
        schema=TestScenariosResult,
    )

    valid_scenarios = [item for item in result.test_scenarios if item.title.strip()][: config.max_test_scenarios]
    scenarios = [
        {
            "id": f"TS-{index}",
            "title": scenario.title.strip(),
            "story_ids": _known(scenario.story_ids, story_ids),
        }
        for index, scenario in enumerate(valid_scenarios, start=1)
    ]

    return {
        "test_scenarios": scenarios,
        "token_usage": token_rows,
    }


# Prevent pytest from collecting this node as a test when it is imported into a test module.
test_scenario_generator.__test__ = False
