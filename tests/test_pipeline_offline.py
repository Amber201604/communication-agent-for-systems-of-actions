"""Offline end-to-end tests driven by the shared use-case dataset.

Each case runs through the real parsers + PM mapping with a scripted FakeLLM
standing in for the model, so we validate wiring, schema validation, date
handling, provenance and PM-event mapping deterministically.
"""

import pytest

from comms_agent.extraction.schema import SourceType
from tests.cases import ALL_CASES, UseCase


def _run(pipeline, case: UseCase):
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


@pytest.mark.parametrize("case", ALL_CASES, ids=lambda c: c.name)
def test_use_case_offline(make_pipeline, case: UseCase):
    pipeline = make_pipeline(case)
    result = _run(pipeline, case)
    case.checks(result.event)
    assert result.event.source_id == case.source_id
    assert result.event.source_type == case.source_type


def test_leave_case_produces_resource_change_event(make_pipeline):
    from comms_agent.bridge.pm_bridge import PMEventType
    from tests.cases import CASE_EMAIL_LEAVE

    pipeline = make_pipeline(CASE_EMAIL_LEAVE)
    result = pipeline.ingest_email(
        CASE_EMAIL_LEAVE.email_raw, reference_date=CASE_EMAIL_LEAVE.reference_date
    )
    types = {e.type for e in result.pm_events}
    assert PMEventType.resource_availability_change in types
    assert PMEventType.task_progress_update in types
