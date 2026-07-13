"""Shared use-case dataset.

Each :class:`UseCase` bundles a realistic input, a reference date, a canned
extraction JSON (used to drive :class:`FakeLLM` in offline tests), and a
``checks`` callable asserting the key facts. The exact same ``checks`` run
against the real model in the ``live`` suite, so offline and live tests verify
the same expectations. This is how we "generate more use cases as test cases".
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from comms_agent.extraction.schema import CommunicationEvent, EventType, SourceType


@dataclass
class UseCase:
    name: str
    source_type: SourceType
    source_id: str
    reference_date: date
    canned_json: str
    checks: Callable[[CommunicationEvent], None]
    # Pipeline input payloads (only the relevant one is set per source type).
    email_raw: str | None = None
    audio_transcript: str | None = None
    chat_text: str | None = None
    live: bool = True
    tags: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# 1. Email: leave request + task completion in one message.
# --------------------------------------------------------------------------- #
def _check_leave_and_done(e: CommunicationEvent) -> None:
    assert EventType.leave_request in e.event_types
    assert len(e.leave_requests) == 1
    lr = e.leave_requests[0]
    assert "maria" in lr.person.lower()
    assert lr.start_date == date(2026, 7, 20)
    assert (lr.days == 3) or (lr.end_date == date(2026, 7, 22))
    assert e.completions and "drywall" in e.completions[0].task.lower()
    assert lr.citations, "leave request must be cited"


CASE_EMAIL_LEAVE = UseCase(
    name="email_leave_and_completion",
    source_type=SourceType.email,
    source_id="<m1@site.com>",
    reference_date=date(2026, 7, 13),
    tags=["leave", "completion"],
    email_raw=(
        "From: Maria Lopez <maria@site.com>\n"
        "To: David Chen <david@site.com>\n"
        "Subject: Time off next week\n"
        "Message-ID: <m1@site.com>\n"
        "Date: Mon, 13 Jul 2026 09:00:00 +0000\n\n"
        "Hi David,\n\n"
        "I need to take 3 days off starting next Monday for a family matter. "
        "Also, the drywall on level 2 is fully done as of today.\n\n"
        "Thanks,\nMaria\n"
    ),
    canned_json=(
        '{"event_types":["leave_request","task_completion"],'
        '"summary":"Maria requests 3 days off from 2026-07-20 and reports level-2 drywall complete.",'
        '"participants":[{"name":"Maria Lopez","email":"maria@site.com","role":"sender"}],'
        '"leave_requests":[{"person":"Maria Lopez","start_date":"2026-07-20","end_date":"2026-07-22",'
        '"days":3,"reason":"family matter","approver":"David Chen","status":"requested",'
        '"citations":[{"source_type":"email","source_id":"<m1@site.com>","locator":"body",'
        '"quote":"I need to take 3 days off starting next Monday","speaker":"Maria Lopez"}]}],'
        '"completions":[{"task":"Level 2 drywall","status":"completed","percent_complete":100,'
        '"completed_by":"Maria Lopez","on_date":"2026-07-13",'
        '"citations":[{"source_type":"email","source_id":"<m1@site.com>","locator":"body",'
        '"quote":"the drywall on level 2 is fully done as of today","speaker":"Maria Lopez"}]}],'
        '"confidence":0.95,"needs_review":false}'
    ),
    checks=_check_leave_and_done,
)


# --------------------------------------------------------------------------- #
# 2. Foreman audio log: completion + delay/risk + resource ask.
# --------------------------------------------------------------------------- #
def _check_audio_progress(e: CommunicationEvent) -> None:
    assert e.completions, "should capture at least one progress update"
    tasks = " ".join(c.task.lower() for c in e.completions)
    assert "concrete" in tasks or "framing" in tasks
    assert any(
        et in e.event_types
        for et in (EventType.task_completion, EventType.task_update, EventType.risk_or_delay)
    )


CASE_AUDIO_PROGRESS = UseCase(
    name="audio_foreman_progress",
    source_type=SourceType.audio_log,
    source_id="log-2026-07-13-am",
    reference_date=date(2026, 7, 13),
    tags=["completion", "risk"],
    audio_transcript=(
        "Morning, this is the daily log. We finished framing on the third floor. "
        "The concrete pour got pushed to Thursday because the pump truck didn't "
        "show up. I'm gonna need two extra laborers tomorrow to stay on schedule."
    ),
    canned_json=(
        '{"event_types":["task_completion","risk_or_delay","action_item"],'
        '"summary":"Third-floor framing complete; concrete pour delayed to Thursday; needs two laborers.",'
        '"completions":[{"task":"Third floor framing","status":"completed","percent_complete":100,'
        '"completed_by":"foreman","on_date":"2026-07-13",'
        '"citations":[{"source_type":"audio_log","source_id":"log-2026-07-13-am","locator":"transcript",'
        '"quote":"We finished framing on the third floor","speaker":"foreman"}]},'
        '{"task":"Concrete pour","status":"blocked","notes":"pump truck no-show, pushed to Thursday",'
        '"on_date":"2026-07-16",'
        '"citations":[{"source_type":"audio_log","source_id":"log-2026-07-13-am","locator":"transcript",'
        '"quote":"The concrete pour got pushed to Thursday","speaker":"foreman"}]}],'
        '"action_items":[{"task":"Provide two extra laborers","owner":"","due_date":"2026-07-14",'
        '"priority":"high","citations":[{"source_type":"audio_log","source_id":"log-2026-07-13-am",'
        '"locator":"transcript","quote":"need two extra laborers tomorrow","speaker":"foreman"}]}],'
        '"confidence":0.85,"needs_review":false}'
    ),
    checks=_check_audio_progress,
)


# --------------------------------------------------------------------------- #
# 3. Zoom meeting: explicit decision.
# --------------------------------------------------------------------------- #
def _check_decision(e: CommunicationEvent) -> None:
    assert e.decisions, "should capture a decision"
    joined = " ".join(d.statement.lower() for d in e.decisions)
    assert "vendor" in joined or "steel" in joined or "acme" in joined


CASE_ZOOM_DECISION = UseCase(
    name="zoom_vendor_decision",
    source_type=SourceType.zoom,
    source_id="zoom-2026-07-10",
    reference_date=date(2026, 7, 13),
    tags=["decision"],
    chat_text=(
        "10:02:11 From David Chen to Everyone: Do we go with Acme Steel or BuildRight?\n"
        "10:02:40 From Priya Patel to Everyone: Acme is cheaper and can deliver by the 22nd.\n"
        "10:03:05 From David Chen to Everyone: Ok, let's lock in Acme Steel then.\n"
        "10:03:12 From Priya Patel to Everyone: Agreed.\n"
    ),
    canned_json=(
        '{"event_types":["decision"],'
        '"summary":"Team decided to use Acme Steel as the steel vendor.",'
        '"decisions":[{"statement":"Use Acme Steel as the steel vendor",'
        '"decided_by":["David Chen","Priya Patel"],"implicit":false,'
        '"citations":[{"source_type":"zoom","source_id":"zoom-2026-07-10","locator":"10:03:05",'
        '"quote":"let\'s lock in Acme Steel then","speaker":"David Chen"}]}],'
        '"confidence":0.9,"needs_review":false}'
    ),
    checks=_check_decision,
)


# --------------------------------------------------------------------------- #
# 4. WeChat: quick leave note (short, informal).
# --------------------------------------------------------------------------- #
def _check_wechat_leave(e: CommunicationEvent) -> None:
    assert e.leave_requests, "should capture the sick day"
    lr = e.leave_requests[0]
    assert lr.start_date == date(2026, 7, 14)
    assert "wei" in lr.person.lower() or "li" in lr.person.lower()


CASE_WECHAT_LEAVE = UseCase(
    name="wechat_sick_day",
    source_type=SourceType.wechat,
    source_id="wechat-grp-42",
    reference_date=date(2026, 7, 13),
    tags=["leave"],
    chat_text=(
        "Li Wei 2026-07-13 20:14:00\n"
        "Boss I'm not feeling well, I'll take tomorrow off to see the doctor.\n"
    ),
    canned_json=(
        '{"event_types":["leave_request"],'
        '"summary":"Li Wei will take a sick day tomorrow (2026-07-14).",'
        '"leave_requests":[{"person":"Li Wei","start_date":"2026-07-14","end_date":"2026-07-14",'
        '"days":1,"reason":"sick / doctor visit","status":"requested",'
        '"citations":[{"source_type":"wechat","source_id":"wechat-grp-42","locator":"2026-07-13 20:14:00",'
        '"quote":"I\'ll take tomorrow off to see the doctor","speaker":"Li Wei"}]}],'
        '"confidence":0.9,"needs_review":false}'
    ),
    checks=_check_wechat_leave,
)


# --------------------------------------------------------------------------- #
# 5. Teams: action item assignment with attribution.
# --------------------------------------------------------------------------- #
def _check_action_item(e: CommunicationEvent) -> None:
    assert e.action_items, "should capture an action item"
    ai = e.action_items[0]
    assert ai.owner, "action item must have an owner"
    assert "permit" in ai.task.lower() or "inspection" in ai.task.lower()


CASE_TEAMS_ACTION = UseCase(
    name="teams_action_item",
    source_type=SourceType.teams,
    source_id="teams-thread-9",
    reference_date=date(2026, 7, 13),
    tags=["action_item"],
    chat_text=(
        "[9:15 AM] David Chen: The city inspection is Friday. Someone needs to pull the "
        "updated electrical permit before then.\n"
        "[9:16 AM] Sam Rivera: I'll handle the electrical permit, will have it by Thursday.\n"
    ),
    canned_json=(
        '{"event_types":["action_item"],'
        '"summary":"Sam Rivera will pull the updated electrical permit by Thursday before Friday inspection.",'
        '"action_items":[{"task":"Pull updated electrical permit","owner":"Sam Rivera",'
        '"due_date":"2026-07-16","priority":"high",'
        '"citations":[{"source_type":"teams","source_id":"teams-thread-9","locator":"9:16 AM",'
        '"quote":"I\'ll handle the electrical permit, will have it by Thursday","speaker":"Sam Rivera"}]}],'
        '"confidence":0.9,"needs_review":false}'
    ),
    checks=_check_action_item,
)


# --------------------------------------------------------------------------- #
# 6. Ambiguous email -> should flag for review, not hallucinate.
# --------------------------------------------------------------------------- #
def _check_ambiguous(e: CommunicationEvent) -> None:
    assert e.needs_review is True or e.confidence < 0.6
    assert not e.leave_requests, "must not invent a concrete leave from vague text"


CASE_AMBIGUOUS = UseCase(
    name="ambiguous_maybe_off",
    source_type=SourceType.email,
    source_id="<amb1@site.com>",
    reference_date=date(2026, 7, 13),
    tags=["ambiguous", "review"],
    email_raw=(
        "From: Tom Ng <tom@site.com>\n"
        "To: David Chen <david@site.com>\n"
        "Subject: maybe\n"
        "Message-ID: <amb1@site.com>\n"
        "Date: Mon, 13 Jul 2026 11:00:00 +0000\n\n"
        "Might need some time off at some point, not sure yet. Will keep you posted.\n"
    ),
    canned_json=(
        '{"event_types":["general_info"],'
        '"summary":"Tom vaguely mentions possibly needing time off later; nothing concrete.",'
        '"leave_requests":[],"confidence":0.4,"needs_review":true}'
    ),
    checks=_check_ambiguous,
)


ALL_CASES: list[UseCase] = [
    CASE_EMAIL_LEAVE,
    CASE_AUDIO_PROGRESS,
    CASE_ZOOM_DECISION,
    CASE_WECHAT_LEAVE,
    CASE_TEAMS_ACTION,
    CASE_AMBIGUOUS,
]

LIVE_CASES: list[UseCase] = [c for c in ALL_CASES if c.live]


def canned_responder(case: UseCase) -> Callable[[str, list[dict]], str | None]:
    """A :class:`FakeLLM` responder that returns ``case.canned_json``.

    Ignores the actual prompt (offline determinism); the point of offline tests
    is to validate parsing, schema validation, provenance and PM mapping, not
    the model itself.
    """

    def _responder(_last_user: str, _messages: list[dict]) -> str:
        return case.canned_json

    return _responder
