"""Live accuracy tests against the real gpt-5.6 models.

Skipped automatically unless ``OPENAI_API_KEY`` is set. These run the SAME
``checks`` as the offline suite, but the structured output comes from the real
model, so they measure genuine parsing accuracy.

Run with:  pytest -m live
"""

from __future__ import annotations

import os

import pytest

from comms_agent.bridge.pm_bridge import NoopSink, PMBridge
from comms_agent.config import Settings
from comms_agent.extraction.extractor import Extractor
from comms_agent.extraction.schema import SourceType
from comms_agent.llm.client import LLMClient
from comms_agent.pipeline import CommsPipeline
from tests.cases import LIVE_CASES, UseCase

pytestmark = pytest.mark.live

_HAS_KEY = bool(os.environ.get("OPENAI_API_KEY"))


@pytest.fixture(scope="module")
def live_pipeline() -> CommsPipeline:
    if not _HAS_KEY:
        pytest.skip("OPENAI_API_KEY not set; skipping live tests")
    settings = Settings(env="dev", pm_bridge_mode="noop")  # type: ignore[call-arg]
    llm = LLMClient(settings)
    extractor = Extractor(llm, settings)
    bridge = PMBridge(sink=NoopSink(), settings=settings)
    return CommsPipeline(llm, settings=settings, extractor=extractor, bridge=bridge)


def _run(pipeline: CommsPipeline, case: UseCase):
    if case.source_type == SourceType.email:
        return pipeline.ingest_email(case.email_raw, reference_date=case.reference_date)
    if case.source_type == SourceType.audio_log:
        return pipeline.ingest_audio(
            source_id=case.source_id,
            transcript=case.audio_transcript,
            reference_date=case.reference_date,
        )
    return pipeline.ingest_chat(
        case.chat_text,
        source_id=case.source_id,
        platform=case.source_type,
        reference_date=case.reference_date,
    )


@pytest.mark.parametrize("case", LIVE_CASES, ids=lambda c: c.name)
def test_live_use_case(live_pipeline: CommsPipeline, case: UseCase):
    result = _run(live_pipeline, case)
    case.checks(result.event)
