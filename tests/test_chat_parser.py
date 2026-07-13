from comms_agent.extraction.schema import SourceType
from comms_agent.parsers.chat_parser import parse_chat


def test_zoom_chat_format():
    text = "10:30:15 From Alice Wong to Everyone: hello team\n"
    t = parse_chat(text, source_id="z1", platform=SourceType.zoom)
    assert t.turns[0].speaker == "Alice Wong"
    assert t.turns[0].timestamp == "10:30:15"
    assert t.turns[0].text == "hello team"


def test_teams_format():
    text = "[9:15 AM] David Chen: pull the permit\n"
    t = parse_chat(text, source_id="tm1", platform=SourceType.teams)
    assert t.turns[0].speaker == "David Chen"
    assert "permit" in t.turns[0].text


def test_wechat_two_line_format():
    text = "Li Wei 2026-07-13 20:14:00\nI'll take tomorrow off\n"
    t = parse_chat(text, source_id="w1", platform=SourceType.wechat)
    assert t.turns[0].speaker == "Li Wei"
    assert t.turns[0].timestamp == "2026-07-13 20:14:00"
    assert "tomorrow off" in t.turns[0].text


def test_continuation_lines_attach_to_prev_speaker():
    text = "Alice: line one\nstill alice\nBob: line two\n"
    t = parse_chat(text, source_id="g1", platform=SourceType.wechat)
    assert len(t.turns) == 2
    assert "still alice" in t.turns[0].text
    assert t.turns[1].speaker == "Bob"


def test_url_not_treated_as_speaker():
    text = "Alice: see http://example.com/x for details\n"
    t = parse_chat(text, source_id="g2", platform=SourceType.wechat)
    assert len(t.turns) == 1
    assert t.turns[0].speaker == "Alice"
