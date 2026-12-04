"""LangGraph definition for SpecWise AI.

Flow:

    requirement_intake
          |
    requirement_extractor
          |-------------------------|--------------------------|
    role_identifier            gap_detector          risk_assumption_analyzer
          |                         |                          |
    epic_generator                  |                          |
          |                         |                          |
    user_story_generator            |                          |
          |                         |                          |
    acceptance_criteria_generator   |                          |
          |                         |                          |
    test_scenario_generator         |                          |
          |-------------------------|--------------------------|
    final_output_formatter  (waits for all three branches)
          |
    quality_check

gap_detector and risk_assumption_analyzer only need the extracted
requirements, so they run in parallel with the story chain.
"""

from langgraph.graph import END, START, StateGraph

from src.formatter import final_output_formatter
from src.nodes import (
    acceptance_criteria_generator,
    epic_generator,
    gap_detector,
    requirement_extractor,
    requirement_intake,
    risk_assumption_analyzer,
    role_identifier,
    test_scenario_generator,
    user_story_generator,
)
from src.state import AgentState
from src.validation import quality_check

# Human-readable labels used by the UI progress display.
NODE_LABELS = {
    "requirement_intake": "Checked the requirement",
    "requirement_extractor": "Extracted requirements",
    "role_identifier": "Identified user roles",
    "epic_generator": "Generated epics",
    "user_story_generator": "Generated user stories",
    "acceptance_criteria_generator": "Generated acceptance criteria",
    "gap_detector": "Found open questions",
    "risk_assumption_analyzer": "Analysed risks and assumptions",
    "test_scenario_generator": "Generated test scenarios",
    "final_output_formatter": "Formatted the PO document",
    "quality_check": "Ran quality checks",
}


def build_specwise_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("requirement_intake", requirement_intake)
    graph.add_node("requirement_extractor", requirement_extractor)
    graph.add_node("role_identifier", role_identifier)
    graph.add_node("epic_generator", epic_generator)
    graph.add_node("user_story_generator", user_story_generator)
    graph.add_node("acceptance_criteria_generator", acceptance_criteria_generator)
    graph.add_node("gap_detector", gap_detector)
    graph.add_node("risk_assumption_analyzer", risk_assumption_analyzer)
    graph.add_node("test_scenario_generator", test_scenario_generator)
    graph.add_node("final_output_formatter", final_output_formatter)
    graph.add_node("quality_check", quality_check)

    graph.add_edge(START, "requirement_intake")
    graph.add_edge("requirement_intake", "requirement_extractor")

    # Story chain
    graph.add_edge("requirement_extractor", "role_identifier")
    graph.add_edge("role_identifier", "epic_generator")
    graph.add_edge("epic_generator", "user_story_generator")
    graph.add_edge("user_story_generator", "acceptance_criteria_generator")
    graph.add_edge("acceptance_criteria_generator", "test_scenario_generator")

    # Parallel branches
    graph.add_edge("requirement_extractor", "gap_detector")
    graph.add_edge("requirement_extractor", "risk_assumption_analyzer")

    # Join: the formatter runs once all three branches have finished.
    graph.add_edge(
        ["test_scenario_generator", "gap_detector", "risk_assumption_analyzer"],
        "final_output_formatter",
    )
    graph.add_edge("final_output_formatter", "quality_check")
    graph.add_edge("quality_check", END)

    return graph


specwise_app = build_specwise_graph().compile()
