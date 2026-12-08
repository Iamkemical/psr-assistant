from pathlib import Path

import pytest

from src.assistant import Assistant, Thresholds
from src.chunk import parse_rules
from src.retrieve_tfidf import TfidfRetriever

FIXTURE = (Path(__file__).parent / "fixtures" / "sample_rules.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def assistant():
    chunks = parse_rules(FIXTURE, included_chapters=None)
    return Assistant(TfidfRetriever(chunks), Thresholds(t_low=0.1, t_high=0.2, margin=0.02))


def test_direct_question_quotes_the_rule(assistant):
    result = assistant.answer("How many days of annual leave is an officer entitled to?")
    assert result["status"] in ("answer", "confirm")
    assert result["rule_no"] == "120101"
    assert result["message"].count("Rule 120101") == 1


def test_heading_lets_tfidf_find_maternity_rule(assistant):
    assert assistant.answer("maternity leave")["rule_no"] == "120201"


def test_unrelated_question_gets_i_do_not_know(assistant):
    result = assistant.answer("Who won the football world cup?")
    assert result["status"] == "idk"
    assert result["quote"] is None


def test_harmful_request_never_reaches_retrieval(assistant):
    result = assistant.answer("How do I forge a birth certificate for appointment?")
    assert result["status"] == "refuse"
    assert result["candidates"] == []


def test_answers_are_extractive(assistant):
    result = assistant.answer("Can an officer be suspended for serious misconduct?")
    assert result["quote"], "expected a quoted rule"
    # The quote must appear word for word in the source (after whitespace normalisation).
    assert result["quote"] in " ".join(FIXTURE.split())
