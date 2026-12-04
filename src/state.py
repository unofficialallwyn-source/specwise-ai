"""Graph state definition for SpecWise AI."""

import operator
from typing import Annotated, Any, Dict, List, TypedDict


class AgentState(TypedDict, total=False):
    raw_requirement: str
    feature_summary: str
    identified_roles: List[str]
    # Structured items are stored as plain dicts (pydantic model_dump output)
    # so the state stays serialisable.
    functional_requirements: List[Dict[str, Any]]
    non_functional_requirements: List[Dict[str, Any]]
    epics: List[Dict[str, Any]]
    user_stories: List[Dict[str, Any]]
    acceptance_criteria: List[Dict[str, Any]]
    open_questions: List[str]
    assumptions: List[str]
    risks: List[str]
    test_scenarios: List[Dict[str, Any]]
    dependencies: List[str]
    final_output: str
    quality_report: Dict[str, Any]
    # Token usage is collected per run inside the state. The reducer appends
    # rows from every node, including nodes that run in parallel.
    token_usage: Annotated[List[Dict[str, Any]], operator.add]
