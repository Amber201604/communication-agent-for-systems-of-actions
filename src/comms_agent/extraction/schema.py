"""Structured output schemas shared across all channels.

Every parser (email, audio, chat) converges on a single
:class:`CommunicationEvent`. Downstream systems -- the project-management
agent in particular -- consume only this schema, so a new input channel never
requires changes on the consumer side. Every extracted fact carries at least
one :class:`Citation` back to the source so claims are auditable.
"""

from __future__ import annotations

from datetime import date
from enum import Enum

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    email = "email"
    audio_log = "audio_log"
    wechat = "wechat"
    teams = "teams"
    zoom = "zoom"
    document = "document"
    other = "other"


class EventType(str, Enum):
    leave_request = "leave_request"
    task_completion = "task_completion"
    task_update = "task_update"
    decision = "decision"
    action_item = "action_item"
    risk_or_delay = "risk_or_delay"
    general_info = "general_info"


class Citation(BaseModel):
    source_type: SourceType
    source_id: str = Field(description="Message-ID, file name, meeting id, etc.")
    locator: str = Field(
        default="",
        description="Where in the source: message id, line range, or timestamp.",
    )
    quote: str = Field(default="", description="Verbatim snippet supporting the claim.")
    speaker: str = Field(default="", description="Attributed author/speaker of the quote.")


class Participant(BaseModel):
    name: str
    email: str = ""
    role: str = ""


class ActionItem(BaseModel):
    task: str
    owner: str = Field(default="", description="Normalized name of the responsible person.")
    due_date: date | None = None
    priority: str = Field(default="normal", description="low | normal | high")
    citations: list[Citation] = Field(default_factory=list)


class Decision(BaseModel):
    statement: str
    decided_by: list[str] = Field(default_factory=list)
    implicit: bool = Field(
        default=False,
        description="True when inferred from silence/no objection rather than stated.",
    )
    citations: list[Citation] = Field(default_factory=list)


class LeaveRequest(BaseModel):
    person: str
    start_date: date | None = None
    end_date: date | None = None
    days: float | None = None
    reason: str = ""
    approver: str = ""
    status: str = Field(default="requested", description="requested | approved | denied")
    citations: list[Citation] = Field(default_factory=list)


class CompletionUpdate(BaseModel):
    """A task-completion / progress fact, typically from a foreman audio log."""

    task: str
    task_id: str = ""
    status: str = Field(default="completed", description="completed | in_progress | blocked")
    percent_complete: float | None = None
    completed_by: str = ""
    on_date: date | None = None
    notes: str = ""
    citations: list[Citation] = Field(default_factory=list)


class CommunicationEvent(BaseModel):
    """Unified, citation-backed output for one processed communication."""

    source_type: SourceType
    source_id: str
    event_types: list[EventType] = Field(default_factory=list)
    summary: str = ""
    participants: list[Participant] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    leave_requests: list[LeaveRequest] = Field(default_factory=list)
    completions: list[CompletionUpdate] = Field(default_factory=list)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    needs_review: bool = False

    def is_actionable(self) -> bool:
        return bool(
            self.action_items or self.leave_requests or self.completions or self.decisions
        )
