"""Bridge from communication events to the project-management agent.

The communication agent does not itself replan; it emits well-typed
:class:`PMEvent` messages that the (separate) project-management agent consumes
to auto-adjust the plan. Example: a parsed leave request becomes a
``resource_availability_change`` event carrying the person and date range, which
lets the PM agent shift dependent tasks.

Three delivery sinks are supported so the same code runs across environments:

* ``file``  -- append JSON lines to a local file (dev/test, and an audit trail),
* ``http``  -- POST each event to the PM agent's ingest endpoint (prod),
* ``noop``  -- drop events (dry runs).
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from comms_agent.config import Settings, get_settings
from comms_agent.extraction.schema import CommunicationEvent


class PMEventType(str, Enum):
    resource_availability_change = "resource_availability_change"
    task_progress_update = "task_progress_update"
    new_task = "new_task"
    decision_record = "decision_record"
    risk_flag = "risk_flag"


class PMEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: PMEventType
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    source_type: str = ""
    source_id: str = ""
    confidence: float = 1.0
    needs_review: bool = False
    payload: dict[str, Any] = Field(default_factory=dict)


def to_pm_events(comm: CommunicationEvent) -> list[PMEvent]:
    """Map a :class:`CommunicationEvent` into project-management events."""
    events: list[PMEvent] = []

    def _meta() -> dict:
        return {
            "source_type": comm.source_type.value,
            "source_id": comm.source_id,
            "confidence": comm.confidence,
            "needs_review": comm.needs_review,
        }

    for leave in comm.leave_requests:
        events.append(
            PMEvent(
                type=PMEventType.resource_availability_change,
                payload={
                    "person": leave.person,
                    "unavailable_from": leave.start_date.isoformat() if leave.start_date else None,
                    "unavailable_to": leave.end_date.isoformat() if leave.end_date else None,
                    "days": leave.days,
                    "reason": leave.reason,
                    "status": leave.status,
                    "approver": leave.approver,
                    "citations": [c.model_dump() for c in leave.citations],
                },
                **_meta(),
            )
        )

    for comp in comm.completions:
        events.append(
            PMEvent(
                type=PMEventType.task_progress_update,
                payload={
                    "task": comp.task,
                    "task_id": comp.task_id,
                    "status": comp.status,
                    "percent_complete": comp.percent_complete,
                    "completed_by": comp.completed_by,
                    "on_date": comp.on_date.isoformat() if comp.on_date else None,
                    "notes": comp.notes,
                    "citations": [c.model_dump() for c in comp.citations],
                },
                **_meta(),
            )
        )

    for item in comm.action_items:
        events.append(
            PMEvent(
                type=PMEventType.new_task,
                payload={
                    "task": item.task,
                    "owner": item.owner,
                    "due_date": item.due_date.isoformat() if item.due_date else None,
                    "priority": item.priority,
                    "citations": [c.model_dump() for c in item.citations],
                },
                **_meta(),
            )
        )

    for decision in comm.decisions:
        events.append(
            PMEvent(
                type=PMEventType.decision_record,
                payload={
                    "statement": decision.statement,
                    "decided_by": decision.decided_by,
                    "implicit": decision.implicit,
                    "citations": [c.model_dump() for c in decision.citations],
                },
                **_meta(),
            )
        )

    return events


class Sink(ABC):
    @abstractmethod
    def emit(self, event: PMEvent) -> None: ...


class NoopSink(Sink):
    def emit(self, event: PMEvent) -> None:  # noqa: D401
        return None


class FileSink(Sink):
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event: PMEvent) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(event.model_dump_json() + "\n")


class HttpSink(Sink):
    def __init__(self, url: str, token: str = "") -> None:
        self.url = url
        self.token = token

    def emit(self, event: PMEvent) -> None:
        import httpx

        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        resp = httpx.post(
            self.url, content=event.model_dump_json(), headers=headers, timeout=15.0
        )
        resp.raise_for_status()


def build_sink(settings: Settings | None = None) -> Sink:
    settings = settings or get_settings()
    mode = settings.pm_bridge_mode.lower()
    if mode == "http":
        return HttpSink(settings.pm_bridge_url, settings.pm_bridge_token)
    if mode == "noop":
        return NoopSink()
    return FileSink(settings.pm_bridge_file)


class PMBridge:
    def __init__(self, sink: Sink | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.sink = sink or build_sink(self.settings)

    def dispatch(self, comm: CommunicationEvent) -> list[PMEvent]:
        events = to_pm_events(comm)
        for event in events:
            self.sink.emit(event)
        return events
