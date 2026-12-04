"""Tests for final output formatting."""

from src.formatter import build_traceability_rows, final_output_formatter, format_list_items


def test_format_list_items_returns_not_identified_for_empty_list():
    assert format_list_items([]) == "- Not identified."


def test_format_list_items_converts_items_to_bullets():
    assert format_list_items(["A", "B"]) == "- A\n- B"


def test_final_output_formatter_contains_required_sections():
    state = {
        "feature_summary": "A booking feature.",
        "functional_requirements": ["Search slots"],
        "non_functional_requirements": ["Fast response"],
        "epics": ["Booking Management"],
        "user_stories": ["As a customer, I want to book a slot so that I can reserve time."],
        "acceptance_criteria": ["Given slots exist, when I search, then available slots are shown."],
        "open_questions": ["Should users cancel bookings?"],
        "assumptions": ["Users have accounts."],
        "risks": ["Slot conflicts may occur."],
        "dependencies": ["Calendar service"],
        "test_scenarios": ["Search available slots"],
    }

    result = final_output_formatter(state)
    final_output = result["final_output"]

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

    for section in required_sections:
        assert section in final_output

    assert "A booking feature." in final_output
    assert "Search slots" in final_output


def build_structured_state():
    return {
        "feature_summary": "A booking feature.",
        "functional_requirements": [{"id": "FR-1", "text": "Search slots"}, {"id": "FR-2", "text": "Export"}],
        "non_functional_requirements": [{"id": "NFR-1", "text": "Fast response"}],
        "epics": [{"id": "EP-1", "title": "Booking", "requirement_ids": ["FR-1"]}],
        "user_stories": [
            {"id": "US-1", "epic_id": "EP-1", "role": "admin", "want": "to search", "benefit": "I find slots"}
        ],
        "acceptance_criteria": [{"story_id": "US-1", "criteria": ["Given slots, when I search, then I see them."]}],
        "open_questions": [],
        "assumptions": [],
        "risks": [],
        "dependencies": [],
        "test_scenarios": [{"id": "TS-1", "title": "Search works", "story_ids": ["US-1"]}],
    }


def test_formatter_nests_acceptance_criteria_under_each_story():
    final_output = final_output_formatter(build_structured_state())["final_output"]

    story_block = final_output.split("### US-1 · EP-1", 1)[1].split("## 6.", 1)[0]
    assert "As an admin, I want to search so that I find slots." in story_block
    assert "**Acceptance Criteria**" in story_block
    assert "Given slots, when I search, then I see them." in story_block
    assert "- **FR-1** Search slots" in final_output
    assert "- **EP-1** Booking _(covers FR-1)_" in final_output
    assert "- **TS-1** Search works _(covers US-1)_" in final_output


def test_traceability_rows_link_requirement_to_tests():
    rows = build_traceability_rows(build_structured_state())

    assert rows == [
        {"requirement": "FR-1", "epics": "EP-1", "user_stories": "US-1", "test_scenarios": "TS-1"},
        {"requirement": "FR-2", "epics": "—", "user_stories": "—", "test_scenarios": "—"},
    ]
    final_output = final_output_formatter(build_structured_state())["final_output"]
    assert "| FR-1 | EP-1 | US-1 | TS-1 |" in final_output
