"""Validation helpers for SpecWise AI output."""

from typing import Any, Dict, List

from src.app_logging import get_logger, log_event

logger = get_logger(__name__)


def validate_specwise_result(
    specwise_result: Dict[str, Any],
    sample_input_state: Dict[str, Any],
    forbidden_terms: List[str],
) -> Dict[str, Any]:
    fields_valid = True
    raw_requirement_valid = True
    sections_valid = True
    content_valid = True

    expected_fields = [
        "raw_requirement",
        "feature_summary",
        "identified_roles",
        "functional_requirements",
        "non_functional_requirements",
        "epics",
        "user_stories",
        "acceptance_criteria",
        "open_questions",
        "assumptions",
        "risks",
        "test_scenarios",
        "dependencies",
        "final_output",
    ]

    missing_fields = []

    for field in expected_fields:
        if field not in specwise_result:
            missing_fields.append(field)

    if missing_fields:
        fields_valid = False
        log_event(logger, "validation_missing_fields", missing_fields=missing_fields)
    else:
        log_event(logger, "validation_fields_passed")

    input_requirement = sample_input_state["raw_requirement"]

    if specwise_result.get("raw_requirement", "") == input_requirement:
        log_event(logger, "validation_raw_requirement_passed")
    else:
        raw_requirement_valid = False
        log_event(logger, "validation_raw_requirement_failed")

    required_sections = [
        "Feature Summary",
        "Functional Requirements",
        "Non-Functional Requirements",
        "Epics",
        "User Stories",
        "Acceptance Criteria",
        "Open Questions",
        "Assumptions",
        "Risks",
        "Dependencies",
        "Test Scenarios",
    ]

    missing_sections = []
    final_output = specwise_result.get("final_output", "")

    for section in required_sections:
        if section not in final_output:
            missing_sections.append(section)

    if missing_sections:
        sections_valid = False
        log_event(logger, "validation_missing_sections", missing_sections=missing_sections)
    else:
        log_event(logger, "validation_sections_passed")

    found_forbidden_terms = []
    final_output_lower = final_output.lower()

    for term in forbidden_terms:
        if term.lower() in final_output_lower:
            found_forbidden_terms.append(term)

    if found_forbidden_terms:
        content_valid = False
        log_event(logger, "validation_forbidden_terms_found", found_forbidden_terms=found_forbidden_terms)
    else:
        log_event(logger, "validation_content_passed")

    return {
        "fields_valid": fields_valid,
        "missing_fields": missing_fields,
        "raw_requirement_valid": raw_requirement_valid,
        "sections_valid": sections_valid,
        "missing_sections": missing_sections,
        "content_valid": content_valid,
        "found_forbidden_terms": found_forbidden_terms,
    }


REQUIRED_SECTIONS = [
    "Feature Summary",
    "Functional Requirements",
    "Non-Functional Requirements",
    "Epics",
    "User Stories",
    "Acceptance Criteria",
    "Open Questions",
    "Assumptions",
    "Risks",
    "Dependencies",
    "Test Scenarios",
    "Traceability Matrix",
]


def _dict_items(state: Dict[str, Any], key: str) -> List[Dict[str, Any]]:
    return [item for item in state.get(key, []) or [] if isinstance(item, dict)]


def build_quality_report(spec_state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Check a generated result for completeness and traceability.

    errors: the document is missing something essential.
    warnings: the document is usable but has gaps a reviewer should look at.
    """
    errors: List[str] = []
    warnings: List[str] = []

    requirements = _dict_items(spec_state, "functional_requirements")
    epics = _dict_items(spec_state, "epics")
    stories = _dict_items(spec_state, "user_stories")
    scenarios = _dict_items(spec_state, "test_scenarios")
    criteria = {
        entry.get("story_id"): entry.get("criteria", [])
        for entry in _dict_items(spec_state, "acceptance_criteria")
    }

    if not str(spec_state.get("feature_summary", "")).strip():
        errors.append("Feature summary is empty.")
    if not requirements:
        errors.append("No functional requirements were generated.")
    if not epics:
        errors.append("No epics were generated.")
    if not stories:
        errors.append("No user stories were generated.")

    final_output = spec_state.get("final_output", "")
    missing_sections = [section for section in REQUIRED_SECTIONS if section not in final_output]
    if missing_sections:
        errors.append(f"Final document is missing sections: {', '.join(missing_sections)}.")

    epic_ids = {epic["id"] for epic in epics}
    covered_requirements = {req_id for epic in epics for req_id in epic.get("requirement_ids", [])}
    uncovered_requirements = [req["id"] for req in requirements if req["id"] not in covered_requirements]
    if uncovered_requirements:
        warnings.append(f"Requirements not covered by any epic: {', '.join(uncovered_requirements)}.")

    stories_by_epic = {story.get("epic_id") for story in stories}
    empty_epics = [epic["id"] for epic in epics if epic["id"] not in stories_by_epic]
    if empty_epics:
        warnings.append(f"Epics with no user stories: {', '.join(empty_epics)}.")

    unlinked_stories = [story["id"] for story in stories if story.get("epic_id") not in epic_ids]
    if unlinked_stories:
        warnings.append(f"User stories not linked to an epic: {', '.join(unlinked_stories)}.")

    stories_without_criteria = [story["id"] for story in stories if not criteria.get(story["id"])]
    if stories_without_criteria:
        warnings.append(f"User stories without acceptance criteria: {', '.join(stories_without_criteria)}.")

    tested_stories = {story_id for scenario in scenarios for story_id in scenario.get("story_ids", [])}
    untested_stories = [story["id"] for story in stories if story["id"] not in tested_stories]
    if untested_stories:
        warnings.append(f"User stories without a test scenario: {', '.join(untested_stories)}.")

    for key, label in [("open_questions", "open questions"), ("risks", "risks"), ("test_scenarios", "test scenarios")]:
        if not spec_state.get(key):
            warnings.append(f"No {label} were generated.")

    report = {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "functional_requirements": len(requirements),
            "epics": len(epics),
            "user_stories": len(stories),
            "acceptance_criteria": sum(len(items) for items in criteria.values()),
            "test_scenarios": len(scenarios),
        },
    }

    log_event(
        logger,
        "quality_report_built",
        passed=report["passed"],
        error_count=len(errors),
        warning_count=len(warnings),
    )
    return report


def quality_check(spec_state: Dict[str, Any]) -> dict:
    """Graph node that attaches the quality report to the state."""
    return {"quality_report": build_quality_report(spec_state)}
