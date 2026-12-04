"""End-to-end graph tests using a fake LLM (no provider calls)."""

import threading

import pytest

from src.graph_builder import NODE_LABELS, build_specwise_graph, specwise_app
from src.token_logger import summarize_token_usage
from tests.conftest import FakeLLM

SAMPLE = "Build an online appointment booking system where customers can book slots and admins manage availability."
LLM_STEPS = {
    "requirement_extractor",
    "role_identifier",
    "epic_generator",
    "user_story_generator",
    "acceptance_criteria_generator",
    "gap_detector",
    "risk_assumption_analyzer",
    "test_scenario_generator",
}


@pytest.mark.parametrize("structured_mode", ["on", "off"])
def test_full_graph_produces_traceable_output(fake_llm, monkeypatch, structured_mode):
    monkeypatch.setenv("SPECWISE_STRUCTURED_OUTPUT", structured_mode)

    result = specwise_app.invoke({"raw_requirement": SAMPLE})

    assert [req["id"] for req in result["functional_requirements"]] == ["FR-1", "FR-2", "FR-3", "FR-4"]
    assert [epic["id"] for epic in result["epics"]] == ["EP-1", "EP-2"]
    # Unknown requirement id FR-99 is dropped.
    assert result["epics"][1]["requirement_ids"] == ["FR-4"]

    stories = result["user_stories"]
    assert [story["id"] for story in stories] == ["US-1", "US-2", "US-3"]
    assert stories[2]["epic_id"] == "EP-2"

    # Acceptance criteria are per story; the unknown story US-404 is dropped.
    assert [entry["story_id"] for entry in result["acceptance_criteria"]] == ["US-1", "US-2", "US-3"]
    assert len(result["acceptance_criteria"][1]["criteria"]) == 2

    # Test scenarios link back to known stories only.
    assert result["test_scenarios"][1]["story_ids"] == ["US-2"]

    final_output = result["final_output"]
    assert "### US-2 · EP-1" in final_output
    assert "As a customer, I want to book a slot so that I reserve time." in final_output
    assert "| FR-4 | EP-2 | US-3 | TS-3 |" in final_output

    report = result["quality_report"]
    assert report["passed"] is True
    assert report["errors"] == []
    assert report["warnings"] == []

    # Token usage lives in the run's state: one row per LLM step.
    assert {row["node"] for row in result["token_usage"]} == LLM_STEPS
    assert summarize_token_usage(result["token_usage"])["llm_calls"] == 8
    assert sorted(fake_llm.calls) == sorted(LLM_STEPS)


def test_graph_runs_independent_branches_in_parallel():
    graph = build_specwise_graph().compile().get_graph()
    edges = {(edge.source, edge.target) for edge in graph.edges}

    assert ("requirement_extractor", "gap_detector") in edges
    assert ("requirement_extractor", "risk_assumption_analyzer") in edges
    assert ("requirement_extractor", "role_identifier") in edges
    assert ("gap_detector", "final_output_formatter") in edges
    assert ("risk_assumption_analyzer", "final_output_formatter") in edges
    assert ("test_scenario_generator", "final_output_formatter") in edges
    # gap/risk no longer wait on the story chain.
    assert ("acceptance_criteria_generator", "gap_detector") not in edges


def test_parallel_branches_overlap_in_time(fake_llm):
    """gap_detector and risk_assumption_analyzer start before the story chain ends."""
    fake_llm.calls.clear()
    specwise_app.invoke({"raw_requirement": SAMPLE})
    calls = fake_llm.calls

    assert calls.index("gap_detector") < calls.index("test_scenario_generator")
    assert calls.index("risk_assumption_analyzer") < calls.index("test_scenario_generator")


def test_streaming_reports_every_node_once(fake_llm):
    seen = []
    for update in specwise_app.stream({"raw_requirement": SAMPLE}, stream_mode="updates"):
        seen.extend(update.keys())

    assert sorted(seen) == sorted(NODE_LABELS)


def test_concurrent_runs_keep_token_usage_separate(monkeypatch):
    """Two runs at the same time must not see each other's token rows."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    from src import nodes

    llm = FakeLLM()
    monkeypatch.setattr(nodes, "get_llm_client", lambda: llm)

    results = {}

    def run(name):
        results[name] = specwise_app.invoke({"raw_requirement": f"{SAMPLE} ({name})"})

    threads = [threading.Thread(target=run, args=(name,)) for name in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    for name in ("a", "b"):
        assert len(results[name]["token_usage"]) == 8
    assert len(llm.calls) == 16


def test_quality_report_flags_missing_acceptance_criteria(fake_llm):
    fake_llm.responses = dict(fake_llm.responses)
    fake_llm.responses["acceptance_criteria_generator"] = {
        "acceptance_criteria": [{"story_id": "US-1", "criteria": ["Given x, when y, then z."]}]
    }

    result = specwise_app.invoke({"raw_requirement": SAMPLE})
    warnings = result["quality_report"]["warnings"]

    assert result["quality_report"]["passed"] is True
    assert any("without acceptance criteria: US-2, US-3" in warning for warning in warnings)
