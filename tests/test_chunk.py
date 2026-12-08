from pathlib import Path

from src.chunk import parse_rules

FIXTURE = (Path(__file__).parent / "fixtures" / "sample_rules.txt").read_text(encoding="utf-8")


def test_one_chunk_per_rule():
    chunks = parse_rules(FIXTURE, included_chapters=None)
    assert [c.rule_no for c in chunks] == ["020101", "020102", "030101", "030102", "120101", "120102", "120201"]


def test_multiline_rule_is_joined():
    chunks = {c.rule_no: c for c in parse_rules(FIXTURE, included_chapters=None)}
    assert chunks["020101"].text == "Appointments to posts shall be made on merit following public advertisement of the vacancy."


def test_headings_are_attached_and_indexed():
    chunk = {c.rule_no: c for c in parse_rules(FIXTURE, included_chapters=None)}["120201"]
    assert chunk.chapter == "Chapter 12: LEAVE"
    assert chunk.section == "Section 2: MATERNITY LEAVE"
    # The rule text never says "maternity"; only the heading does.
    assert "maternity" not in chunk.text.lower()
    assert "MATERNITY" in chunk.index_text()


def test_chapter_filter():
    chunks = parse_rules(FIXTURE, included_chapters={"12"})
    assert {c.rule_no[:2] for c in chunks} == {"12"}


def test_long_rule_is_split_and_keeps_rule_number():
    chunks = [c for c in parse_rules(FIXTURE, included_chapters=None, max_words=20) if c.rule_no == "120201"]
    assert len(chunks) > 1
    assert [c.chunk_id for c in chunks][:2] == ["120201-a", "120201-b"]
    assert all(c.rule_no == "120201" for c in chunks)
    assert all(len(c.text.split()) <= 20 for c in chunks)


def test_running_header_does_not_split_rule_or_reset_section():
    text = (
        "CHAPTER 12\nLEAVE\nSECTION 1 - GENERAL\n"
        "120101: - An officer shall be entitled to leave\n"
        "=== page 2 ===\nChapter 12\nSICK LEAVE RULES\n"
        "as provided in this Chapter.\n"
        '120102:- "Leave Year" is the period between January and December.\n'
    )
    chunks = parse_rules(text, included_chapters=None)
    assert [c.rule_no for c in chunks] == ["120101", "120102"]
    assert chunks[0].text == "An officer shall be entitled to leave as provided in this Chapter."
    assert chunks[0].section == chunks[1].section == "Section 1: GENERAL"
    assert chunks[1].text.startswith('"Leave Year"')


def test_margin_title_is_attached_not_quoted():
    text = "CHAPTER 2\nAPPOINTMENTS\n020301: - Officers on probation serve two years.\n[[TITLE]] Period of Probation\n"
    chunk = parse_rules(text, included_chapters=None)[0]
    assert chunk.title == "Period of Probation"
    assert "Probation" not in chunk.text.split(".")[-1]
    assert "Period of Probation" in chunk.index_text()


def test_rule_start_versus_cross_reference():
    """Real lines from the OCR'd 2021 Rules."""
    from src.extract import match_rule

    starts = [("120101: - \u201cLeave\u201d is", "12"), ("100305: - if it is presented", "10"),
              ("120228: - a)Study leave", "12"), ("020401 There may", "02")]
    references = [("020102(iv);", "02"), ("020206(f).", "17"), ("120212. If he has enjoyed", "2"),
                  ("040206, if the", "04"), ("020206and 020207, P", "02"), ("120227.", "7")]
    assert all(match_rule(line, ch) for line, ch in starts)
    assert not any(match_rule(line, ch) for line, ch in references)
