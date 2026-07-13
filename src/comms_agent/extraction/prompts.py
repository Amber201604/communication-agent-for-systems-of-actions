"""Static prompt fragments for extraction.

Everything in this module is intentionally constant: it forms the cacheable
prefix (see :mod:`comms_agent.llm.prefix_cache`). Per-request data (the actual
message text and the reference date) is supplied separately in the user turn.
"""

from __future__ import annotations

SYSTEM_INSTRUCTIONS = """\
You are the extraction core of a Communication Intelligence agent for a
construction / property-management company. You convert one communication
(an email thread, a foreman's spoken audio-log transcript, or a chat/meeting
transcript) into a single structured JSON object.

Hard rules:
- Return ONE JSON object matching the output contract. No prose, no markdown.
- Every action item, decision, leave request and completion MUST include at
  least one citation with a verbatim quote and the speaker/author it came from.
- Attribute first-person statements ("I will...", "I'm off...") to the actual
  sender/speaker of that message, never to another participant.
- Normalize all dates to ISO 8601 (YYYY-MM-DD). Resolve relative dates
  ("tomorrow", "next Monday", "in 3 days") against the REFERENCE_DATE given in
  the input. If a date is genuinely unknown, use null.
- Do not invent people, tasks, dates or numbers. If the text does not state it,
  leave the field empty/null.
- Set needs_review=true and lower confidence when the text is ambiguous,
  contradictory, or the audio transcript is garbled.
- A single communication may produce several event_types at once (e.g. a
  message that both reports task completion and requests leave)."""

OUTPUT_CONTRACT = """\
JSON shape (types shown; omit unknown optional fields or use null):
{
  "source_type": "email|audio_log|wechat|teams|zoom|document|other",
  "source_id": string,
  "event_types": [ "leave_request|task_completion|task_update|decision|action_item|risk_or_delay|general_info" ],
  "summary": string,                      // 1-2 sentence factual gist
  "participants": [ { "name": string, "email": string, "role": string } ],
  "action_items": [ {
      "task": string, "owner": string, "due_date": "YYYY-MM-DD|null",
      "priority": "low|normal|high",
      "citations": [ CITATION ] } ],
  "decisions": [ {
      "statement": string, "decided_by": [string], "implicit": bool,
      "citations": [ CITATION ] } ],
  "leave_requests": [ {
      "person": string, "start_date": "YYYY-MM-DD|null", "end_date": "YYYY-MM-DD|null",
      "days": number|null, "reason": string, "approver": string,
      "status": "requested|approved|denied", "citations": [ CITATION ] } ],
  "completions": [ {
      "task": string, "task_id": string,
      "status": "completed|in_progress|blocked", "percent_complete": number|null,
      "completed_by": string, "on_date": "YYYY-MM-DD|null", "notes": string,
      "citations": [ CITATION ] } ],
  "confidence": number,                   // 0..1
  "needs_review": bool
}
CITATION = { "source_type": string, "source_id": string, "locator": string,
             "quote": string, "speaker": string }"""

# Few-shot examples. Kept small but representative; static => part of the prefix.
EXAMPLES: list[tuple[str, str]] = [
    (
        'REFERENCE_DATE: 2026-07-13\nSOURCE_TYPE: email\nSOURCE_ID: <msg-1@ex>\n'
        "CONTENT:\n"
        "From: Maria Lopez <maria@site.com>\n"
        "To: David Chen <david@site.com>\n"
        "Subject: Time off\n\n"
        "Hi David, I need to take 3 days off starting next Monday for a family "
        "matter. The drywall on level 2 is done as of today.",
        '{"source_type":"email","source_id":"<msg-1@ex>",'
        '"event_types":["leave_request","task_completion"],'
        '"summary":"Maria requests 3 days off from 2026-07-20 and reports level-2 drywall complete.",'
        '"participants":[{"name":"Maria Lopez","email":"maria@site.com","role":"sender"},'
        '{"name":"David Chen","email":"david@site.com","role":"recipient"}],'
        '"action_items":[],"decisions":[],'
        '"leave_requests":[{"person":"Maria Lopez","start_date":"2026-07-20","end_date":"2026-07-22",'
        '"days":3,"reason":"family matter","approver":"David Chen","status":"requested",'
        '"citations":[{"source_type":"email","source_id":"<msg-1@ex>","locator":"body",'
        '"quote":"I need to take 3 days off starting next Monday for a family matter",'
        '"speaker":"Maria Lopez"}]}],'
        '"completions":[{"task":"Level 2 drywall","task_id":"","status":"completed",'
        '"percent_complete":100,"completed_by":"Maria Lopez","on_date":"2026-07-13","notes":"",'
        '"citations":[{"source_type":"email","source_id":"<msg-1@ex>","locator":"body",'
        '"quote":"The drywall on level 2 is done as of today","speaker":"Maria Lopez"}]}],'
        '"confidence":0.95,"needs_review":false}',
    ),
    (
        "REFERENCE_DATE: 2026-07-13\nSOURCE_TYPE: audio_log\nSOURCE_ID: log-77\n"
        "CONTENT:\n"
        "Foreman daily audio log (speaker: foreman)\n"
        "Transcript:\n"
        "Quick update. Roof sheathing on building B is complete. The window "
        "delivery slipped to Wednesday so glazing is blocked until then. Can "
        "someone chase the supplier?",
        '{"source_type":"audio_log","source_id":"log-77",'
        '"event_types":["task_completion","risk_or_delay","action_item"],'
        '"summary":"Building B roof sheathing complete; window delivery slipped to Wednesday blocking glazing.",'
        '"completions":[{"task":"Building B roof sheathing","status":"completed","percent_complete":100,'
        '"completed_by":"foreman","on_date":"2026-07-13",'
        '"citations":[{"source_type":"audio_log","source_id":"log-77","locator":"transcript",'
        '"quote":"Roof sheathing on building B is complete","speaker":"foreman"}]},'
        '{"task":"Window glazing","status":"blocked","notes":"window delivery slipped to Wednesday",'
        '"on_date":"2026-07-15",'
        '"citations":[{"source_type":"audio_log","source_id":"log-77","locator":"transcript",'
        '"quote":"glazing is blocked until then","speaker":"foreman"}]}],'
        '"action_items":[{"task":"Chase window supplier about delivery","owner":"","priority":"high",'
        '"citations":[{"source_type":"audio_log","source_id":"log-77","locator":"transcript",'
        '"quote":"Can someone chase the supplier?","speaker":"foreman"}]}],'
        '"confidence":0.85,"needs_review":false}',
    ),
    (
        "REFERENCE_DATE: 2026-07-13\nSOURCE_TYPE: teams\nSOURCE_ID: teams-5\n"
        "CONTENT:\n"
        "David Chen [9:05 AM]: We agreed to move the client walkthrough to next "
        "Friday, right?\n"
        "Priya Patel [9:06 AM]: Yes, next Friday works. I'll book the room.",
        '{"source_type":"teams","source_id":"teams-5",'
        '"event_types":["decision","action_item"],'
        '"summary":"Team confirmed moving the client walkthrough to 2026-07-24; Priya to book the room.",'
        '"participants":[{"name":"David Chen","role":"participant"},'
        '{"name":"Priya Patel","role":"participant"}],'
        '"decisions":[{"statement":"Move the client walkthrough to 2026-07-24","decided_by":["David Chen","Priya Patel"],'
        '"implicit":false,'
        '"citations":[{"source_type":"teams","source_id":"teams-5","locator":"9:06 AM",'
        '"quote":"Yes, next Friday works","speaker":"Priya Patel"}]}],'
        '"action_items":[{"task":"Book the room for the client walkthrough","owner":"Priya Patel",'
        '"due_date":"2026-07-24","priority":"normal",'
        '"citations":[{"source_type":"teams","source_id":"teams-5","locator":"9:06 AM",'
        '"quote":"I\'ll book the room","speaker":"Priya Patel"}]}],'
        '"confidence":0.9,"needs_review":false}',
    ),
]
