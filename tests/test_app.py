"""Streamlit UI tests using Streamlit's AppTest runner and the fake LLM."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tests.test_graph import SAMPLE

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


@pytest.fixture
def app(fake_llm):
    return AppTest.from_file(str(APP_PATH), default_timeout=30)


def test_app_renders_empty_state(app):
    app.run()

    assert not app.exception
    assert app.title[0].value == "SpecWise AI"
    assert any("Start by typing" in info.value for info in app.info)


def test_app_generates_document_with_all_tabs(app):
    app.run()
    app.text_area(key="raw_requirement_input").set_value(SAMPLE)
    next(button for button in app.button if button.label == "Generate PO Document").click()
    app.run()

    assert not app.exception
    assert not app.error
    labels = [tab.label for tab in app.tabs]
    for expected in ["User Stories & AC", "Traceability", "Quality Check", "Token Usage"]:
        assert expected in labels
    assert any("All checks passed" in success.value for success in app.success)
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["User stories"] == "3"
    assert metrics["Acceptance criteria"] == "4"
    assert metrics["Quality warnings"] == "0"
    assert metrics["LLM calls"] == "8"


def test_app_rejects_too_long_input_without_calling_llm(app, fake_llm, monkeypatch):
    monkeypatch.setenv("SPECWISE_MAX_INPUT_CHARS", "10")
    app.run()
    app.text_area(key="raw_requirement_input").set_value("x" * 11)
    next(button for button in app.button if button.label == "Generate PO Document").click()
    app.run()

    assert any("too long" in warning.value for warning in app.warning)
    assert fake_llm.calls == []


def test_app_shows_friendly_error_when_llm_fails(app, fake_llm, monkeypatch):
    monkeypatch.setenv("SPECWISE_LLM_MAX_RETRIES", "0")
    fake_llm.failures = {"requirement_extractor": ["error"]}
    app.run()
    app.text_area(key="raw_requirement_input").set_value(SAMPLE)
    next(button for button in app.button if button.label == "Generate PO Document").click()
    app.run()

    assert any("could not complete the AI generation step" in error.value for error in app.error)
