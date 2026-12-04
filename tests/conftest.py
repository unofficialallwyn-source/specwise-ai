"""Shared pytest fixtures for SpecWise AI.

Nothing in the test suite calls a real LLM provider. Graph and node tests use
FakeLLM, which returns canned responses per graph step.
"""

import json
import re
import threading
from typing import Any, Callable, Dict, List, Optional

import pytest

from src import config as config_module
from src import nodes


def clear_config_cache() -> None:
    config_module.get_properties.cache_clear()
    config_module.get_config.cache_clear()


@pytest.fixture(autouse=True)
def _isolate_config():
    """Make sure cached config and LLM clients never leak between tests."""
    clear_config_cache()
    nodes.reset_llm_client()
    yield
    clear_config_cache()
    nodes.reset_llm_client()


BOOKING_RESPONSES: Dict[str, Dict[str, Any]] = {
    "requirement_extractor": {
        "feature_summary": "Online appointment booking for customers with admin-managed availability.",
        "functional_requirements": [
            {"id": "FR-1", "text": "Customers can search available slots."},
            {"id": "FR-2", "text": "Customers can book an appointment."},
            {"id": "FR-3", "text": "Customers receive a booking confirmation."},
            {"id": "FR-4", "text": "Admins can manage availability."},
        ],
        "non_functional_requirements": [
            {"id": "NFR-1", "text": "Search results load within 2 seconds."},
        ],
    },
    "role_identifier": {"identified_roles": ["customer", "admin"]},
    "epic_generator": {
        "epics": [
            {"id": "EP-1", "title": "Booking", "requirement_ids": ["FR-1", "FR-2", "FR-3"]},
            {"id": "EP-2", "title": "Availability management", "requirement_ids": ["FR-4", "FR-99"]},
        ]
    },
    "user_story_generator": {
        "user_stories": [
            {"id": "US-1", "epic_id": "EP-1", "role": "customer", "want": "to search slots", "benefit": "I can pick a time"},
            {"id": "US-2", "epic_id": "EP-1", "role": "customer", "want": "to book a slot", "benefit": "I reserve time"},
            {"id": "US-3", "epic_id": "EP-2", "role": "admin", "want": "to set availability", "benefit": "customers see real slots"},
        ]
    },
    "acceptance_criteria_generator": {
        "acceptance_criteria": [
            {"story_id": "US-1", "criteria": ["Given open slots, when I search, then I see them."]},
            {
                "story_id": "US-2",
                "criteria": [
                    "Given a free slot, when I book, then it is reserved.",
                    "Given a booked slot, when another customer books it, then they see an error.",
                ],
            },
            {"story_id": "US-3", "criteria": ["Given I am an admin, when I add a slot, then customers can see it."]},
            {"story_id": "US-404", "criteria": ["Unknown story should be dropped."]},
        ]
    },
    "gap_detector": {"open_questions": ["Can customers cancel bookings?"]},
    "risk_assumption_analyzer": {
        "assumptions": ["Customers have accounts."],
        "risks": ["Double booking under load."],
        "dependencies": ["Email service"],
    },
    "test_scenario_generator": {
        "test_scenarios": [
            {"id": "TS-1", "title": "Search returns open slots", "story_ids": ["US-1"]},
            {"id": "TS-2", "title": "Booking reserves a slot", "story_ids": ["US-2", "US-404"]},
            {"id": "TS-3", "title": "Admin adds availability", "story_ids": ["US-3"]},
        ]
    },
}


class FakeMessage:
    def __init__(self, content: str, tokens: int = 10):
        self.content = content
        self.usage_metadata = {"input_tokens": tokens, "output_tokens": tokens, "total_tokens": tokens * 2}
        self.response_metadata = {}


class FakeLLM:
    """
    Stand-in for ChatOpenAI.

    responses: canned JSON per step name.
    failures: per step, a list of things to do before succeeding:
      "error" raises an exception, "bad_json" returns unparseable text,
      "bad_schema" returns JSON that does not match the expected shape.
    """

    def __init__(
        self,
        responses: Optional[Dict[str, Dict[str, Any]]] = None,
        failures: Optional[Dict[str, List[str]]] = None,
        on_call: Optional[Callable[[str], None]] = None,
    ):
        self.responses = responses or BOOKING_RESPONSES
        self.failures = {key: list(value) for key, value in (failures or {}).items()}
        self.calls: List[str] = []
        self.on_call = on_call
        self._lock = threading.Lock()

    @staticmethod
    def step_of(prompt: str) -> str:
        match = re.search(r"Step: (\w+)", prompt)
        return match.group(1) if match else ""

    def _next_message(self, prompt: str) -> FakeMessage:
        step = self.step_of(prompt)
        with self._lock:
            self.calls.append(step)
            pending = self.failures.get(step, [])
            failure = pending.pop(0) if pending else None

        if self.on_call:
            self.on_call(step)

        if failure == "error":
            raise RuntimeError(f"provider unavailable for {step}")
        if failure == "bad_json":
            return FakeMessage("this is not json")
        if failure == "bad_schema":
            return FakeMessage(json.dumps({"unexpected": True}))

        return FakeMessage(json.dumps(self.responses[step]))

    # JSON path
    def invoke(self, prompt: str) -> FakeMessage:
        return self._next_message(prompt)

    # Structured output path
    def with_structured_output(self, schema, method=None, include_raw=False):
        fake = self

        class _Runnable:
            def invoke(self, prompt: str):
                message = fake._next_message(prompt)
                try:
                    parsed = schema.model_validate(json.loads(message.content))
                    error = None
                except Exception as parse_error:  # mirrors LangChain's include_raw behaviour
                    parsed, error = None, parse_error
                return {"raw": message, "parsed": parsed, "parsing_error": error}

        return _Runnable()


@pytest.fixture
def fake_llm(monkeypatch):
    """Install a FakeLLM and return it. Tests can tweak .responses or .failures."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    llm = FakeLLM()
    monkeypatch.setattr(nodes, "get_llm_client", lambda: llm)
    return llm
