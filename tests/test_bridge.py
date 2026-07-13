import json
from datetime import date

from comms_agent.bridge.pm_bridge import FileSink, PMBridge, PMEventType, to_pm_events
from comms_agent.extraction.schema import (
    CommunicationEvent,
    CompletionUpdate,
    Decision,
    LeaveRequest,
    SourceType,
)


def _event() -> CommunicationEvent:
    return CommunicationEvent(
        source_type=SourceType.email,
        source_id="<x@y>",
        leave_requests=[
            LeaveRequest(
                person="Maria Lopez",
                start_date=date(2026, 7, 20),
                end_date=date(2026, 7, 22),
                days=3,
                status="requested",
            )
        ],
        completions=[CompletionUpdate(task="Level 2 drywall", status="completed")],
        decisions=[Decision(statement="Use Acme Steel", decided_by=["David"])],
    )


def test_mapping_produces_typed_events():
    events = to_pm_events(_event())
    types = {e.type for e in events}
    assert PMEventType.resource_availability_change in types
    assert PMEventType.task_progress_update in types
    assert PMEventType.decision_record in types


def test_leave_event_payload_carries_dates():
    events = to_pm_events(_event())
    leave = next(e for e in events if e.type == PMEventType.resource_availability_change)
    assert leave.payload["person"] == "Maria Lopez"
    assert leave.payload["unavailable_from"] == "2026-07-20"
    assert leave.payload["unavailable_to"] == "2026-07-22"


def test_file_sink_writes_jsonl(tmp_path):
    path = tmp_path / "events.jsonl"
    bridge = PMBridge(sink=FileSink(path))
    dispatched = bridge.dispatch(_event())
    lines = path.read_text().strip().splitlines()
    assert len(lines) == len(dispatched)
    parsed = json.loads(lines[0])
    assert "type" in parsed and "payload" in parsed
