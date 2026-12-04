"""Convert the final graph state into a clean Product Owner document."""

from typing import Any, Dict, List

from src.state import AgentState
from src.utils import story_sentence

NOT_IDENTIFIED = "- Not identified."


def format_list_items(items: List[Any]) -> str:
    """
    Converts a list of items into bullet-point text.
    If the list is empty, it returns 'Not identified.'
    """
    if not items:
        return NOT_IDENTIFIED

    return "\n".join([f"- {item}" for item in items])


def _ids(values: List[str]) -> str:
    return ", ".join(values) if values else "none"


def format_requirements(requirements: List[Any]) -> str:
    """Bullet list of requirements with their ids."""
    if not requirements:
        return NOT_IDENTIFIED

    lines = []
    for requirement in requirements:
        if isinstance(requirement, dict):
            lines.append(f"- **{requirement.get('id', '')}** {requirement.get('text', '')}")
        else:
            lines.append(f"- {requirement}")
    return "\n".join(lines)


def format_epics(epics: List[Any]) -> str:
    """Bullet list of epics with the requirements they cover."""
    if not epics:
        return NOT_IDENTIFIED

    lines = []
    for epic in epics:
        if isinstance(epic, dict):
            lines.append(
                f"- **{epic.get('id', '')}** {epic.get('title', '')} "
                f"_(covers {_ids(epic.get('requirement_ids', []))})_"
            )
        else:
            lines.append(f"- {epic}")
    return "\n".join(lines)


def criteria_by_story(acceptance_criteria: List[Any]) -> Dict[str, List[str]]:
    """Map story id to its acceptance criteria."""
    mapping: Dict[str, List[str]] = {}
    for entry in acceptance_criteria or []:
        if isinstance(entry, dict):
            mapping.setdefault(entry.get("story_id", ""), []).extend(entry.get("criteria", []))
    return mapping


def format_stories_with_criteria(user_stories: List[Any], acceptance_criteria: List[Any]) -> str:
    """Each user story followed by its own acceptance criteria."""
    if not user_stories:
        return NOT_IDENTIFIED

    criteria_map = criteria_by_story(acceptance_criteria)
    loose_criteria = [entry for entry in acceptance_criteria or [] if not isinstance(entry, dict)]
    blocks = []

    for story in user_stories:
        if not isinstance(story, dict):
            blocks.append(f"- {story}")
            continue

        epic = story.get("epic_id") or "no epic"
        criteria = criteria_map.get(story.get("id", ""), [])
        blocks.append(
            f"### {story.get('id', '')} · {epic}\n\n"
            f"{story_sentence(story)}\n\n"
            f"**Acceptance Criteria**\n\n"
            f"{format_list_items(criteria)}"
        )

    text = "\n\n".join(blocks)

    # Older state shapes stored acceptance criteria as one flat list of strings.
    if loose_criteria:
        text += "\n\n**Acceptance Criteria**\n\n" + format_list_items(loose_criteria)

    return text


def format_test_scenarios(test_scenarios: List[Any]) -> str:
    """Bullet list of test scenarios with the stories they cover."""
    if not test_scenarios:
        return NOT_IDENTIFIED

    lines = []
    for scenario in test_scenarios:
        if isinstance(scenario, dict):
            lines.append(
                f"- **{scenario.get('id', '')}** {scenario.get('title', '')} "
                f"_(covers {_ids(scenario.get('story_ids', []))})_"
            )
        else:
            lines.append(f"- {scenario}")
    return "\n".join(lines)


def build_traceability_rows(spec_state: AgentState) -> List[Dict[str, str]]:
    """One row per functional requirement: requirement → epics → stories → test scenarios."""
    requirements = [item for item in spec_state.get("functional_requirements", []) if isinstance(item, dict)]
    epics = [item for item in spec_state.get("epics", []) if isinstance(item, dict)]
    stories = [item for item in spec_state.get("user_stories", []) if isinstance(item, dict)]
    scenarios = [item for item in spec_state.get("test_scenarios", []) if isinstance(item, dict)]

    rows = []
    for requirement in requirements:
        epic_ids = [epic["id"] for epic in epics if requirement["id"] in epic.get("requirement_ids", [])]
        story_ids = [story["id"] for story in stories if story.get("epic_id") in epic_ids]
        scenario_ids = [
            scenario["id"]
            for scenario in scenarios
            if any(story_id in scenario.get("story_ids", []) for story_id in story_ids)
        ]
        rows.append(
            {
                "requirement": requirement["id"],
                "epics": _ids(epic_ids) if epic_ids else "—",
                "user_stories": _ids(story_ids) if story_ids else "—",
                "test_scenarios": _ids(scenario_ids) if scenario_ids else "—",
            }
        )
    return rows


def format_traceability(spec_state: AgentState) -> str:
    rows = build_traceability_rows(spec_state)
    if not rows:
        return NOT_IDENTIFIED

    lines = [
        "| Requirement | Epics | User Stories | Test Scenarios |",
        "|---|---|---|---|",
    ]
    for row in rows:
        lines.append(f"| {row['requirement']} | {row['epics']} | {row['user_stories']} | {row['test_scenarios']} |")
    return "\n".join(lines)


def final_output_formatter(spec_state: AgentState) -> dict:
    """
    Formats all generated SpecWise AI outputs into a clean
    Product Owner ready document.
    """

    final_output = f"""
# SpecWise AI Output

## 1. Feature Summary

{spec_state.get("feature_summary") or "Not identified."}

## 2. Functional Requirements

{format_requirements(spec_state.get("functional_requirements", []))}

## 3. Non-Functional Requirements

{format_requirements(spec_state.get("non_functional_requirements", []))}

## 4. Epics

{format_epics(spec_state.get("epics", []))}

## 5. User Stories and Acceptance Criteria

{format_stories_with_criteria(spec_state.get("user_stories", []), spec_state.get("acceptance_criteria", []))}

## 6. Open Questions

{format_list_items(spec_state.get("open_questions", []))}

## 7. Assumptions

{format_list_items(spec_state.get("assumptions", []))}

## 8. Risks

{format_list_items(spec_state.get("risks", []))}

## 9. Dependencies

{format_list_items(spec_state.get("dependencies", []))}

## 10. Test Scenarios

{format_test_scenarios(spec_state.get("test_scenarios", []))}

## 11. Traceability Matrix

{format_traceability(spec_state)}
"""

    return {
        "final_output": final_output
    }
