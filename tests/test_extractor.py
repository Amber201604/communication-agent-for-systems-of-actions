from datetime import date

from comms_agent.config import Settings
from comms_agent.extraction.extractor import Extractor
from comms_agent.extraction.schema import SourceType
from comms_agent.llm.client import FakeLLM


def _settings() -> Settings:
    return Settings(env="test")  # type: ignore[call-arg]


def test_provenance_is_forced_not_trusted_from_model():
    # Model tries to claim a different source_id; extractor must overwrite it.
    llm = FakeLLM(responder=lambda *_: '{"source_id":"HACKED","summary":"x"}')
    ext = Extractor(llm, _settings())
    ev = ext.extract("hi", source_type=SourceType.email, source_id="<real@id>")
    assert ev.source_id == "<real@id>"
    assert ev.source_type == SourceType.email


def test_invalid_json_flags_for_review():
    llm = FakeLLM(responder=lambda *_: "not json at all")
    ext = Extractor(llm, _settings())
    ev = ext.extract("hi", source_type=SourceType.email, source_id="<a>")
    assert ev.needs_review is True
    assert ev.confidence == 0.0


def test_embedded_json_is_recovered():
    llm = FakeLLM(responder=lambda *_: 'here you go: {"summary":"ok"} thanks')
    ext = Extractor(llm, _settings())
    ev = ext.extract("hi", source_type=SourceType.wechat, source_id="<a>")
    assert ev.summary == "ok"
    assert ev.needs_review is False


def test_reference_date_is_passed_in_payload():
    captured = {}

    def responder(last_user, messages):
        captured["user"] = last_user
        return "{}"

    llm = FakeLLM(responder=responder)
    ext = Extractor(llm, _settings())
    ext.extract(
        "hello", source_type=SourceType.email, source_id="<a>", reference_date=date(2026, 7, 13)
    )
    assert "REFERENCE_DATE: 2026-07-13" in captured["user"]


def test_prompt_cache_key_is_sent():
    llm = FakeLLM()
    ext = Extractor(llm, _settings())
    ext.extract("hello", source_type=SourceType.email, source_id="<a>")
    assert llm.calls[0]["prompt_cache_key"].startswith("comms-agent:")
    assert llm.calls[0]["json_mode"] is True
