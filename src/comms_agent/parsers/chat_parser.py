"""Chat / meeting transcript ingestion (WeChat, Microsoft Teams, Zoom).

Normalizes the many export formats into a uniform ``speaker | timestamp | text``
sequence so the extractor sees consistent, attributed input regardless of
platform. Unrecognized lines are treated as continuations of the previous
speaker's turn rather than being dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from comms_agent.extraction.schema import SourceType

# Zoom in-meeting chat:  "10:30:15 From Alice Wong to Everyone: message"
_ZOOM_CHAT = re.compile(
    r"^\s*(?P<time>\d{1,2}:\d{2}(?::\d{2})?)\s+From\s+(?P<name>.+?)\s+to\s+.+?:\s*(?P<text>.*)$"
)
# Teams export:  "[10:30 AM] Alice Wong: message"
_TEAMS = re.compile(
    r"^\s*\[(?P<time>\d{1,2}:\d{2}(?:\s*[AP]M)?)\]\s*(?P<name>[^:]+?):\s*(?P<text>.*)$",
    re.IGNORECASE,
)
# WeChat export:  "Alice Wong 2026-07-13 10:30:00"  (message on following lines)
_WECHAT_HEADER = re.compile(
    r"^\s*(?P<name>.+?)\s+(?P<time>\d{4}-\d{2}-\d{2}\s+\d{1,2}:\d{2}(?::\d{2})?)\s*$"
)
# Generic:  "Alice Wong: message"
_GENERIC = re.compile(r"^\s*(?P<name>[^:]{1,40}?):\s*(?P<text>.+)$")


@dataclass
class ChatTurn:
    speaker: str
    timestamp: str
    text: str


@dataclass
class ChatTranscript:
    source_id: str
    platform: SourceType
    turns: list[ChatTurn] = field(default_factory=list)

    def context_text(self) -> str:
        lines = []
        for t in self.turns:
            stamp = f" [{t.timestamp}]" if t.timestamp else ""
            lines.append(f"{t.speaker}{stamp}: {t.text}".rstrip())
        return "\n".join(lines)


def parse_chat(text: str, *, source_id: str, platform: SourceType) -> ChatTranscript:
    turns: list[ChatTurn] = []
    pending_wechat: tuple[str, str] | None = None

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            pending_wechat = None
            continue

        if pending_wechat is not None:
            name, ts = pending_wechat
            turns.append(ChatTurn(speaker=name, timestamp=ts, text=line.strip()))
            pending_wechat = None
            continue

        m = _ZOOM_CHAT.match(line)
        if m:
            turns.append(
                ChatTurn(m.group("name").strip(), m.group("time"), m.group("text").strip())
            )
            continue

        m = _TEAMS.match(line)
        if m:
            turns.append(
                ChatTurn(m.group("name").strip(), m.group("time"), m.group("text").strip())
            )
            continue

        m = _WECHAT_HEADER.match(line)
        if m:
            pending_wechat = (m.group("name").strip(), m.group("time").strip())
            continue

        m = _GENERIC.match(line)
        if m and _looks_like_speaker(m.group("name")):
            turns.append(ChatTurn(m.group("name").strip(), "", m.group("text").strip()))
            continue

        # Continuation of the previous speaker's turn.
        if turns:
            turns[-1].text = f"{turns[-1].text}\n{line.strip()}".strip()
        else:
            turns.append(ChatTurn(speaker="unknown", timestamp="", text=line.strip()))

    return ChatTranscript(source_id=source_id, platform=platform, turns=turns)


def _looks_like_speaker(name: str) -> bool:
    """Reject false positives like URLs or times masquerading as ``name:``."""
    name = name.strip()
    if not name or len(name) > 40:
        return False
    if name.lower().startswith(("http", "www")):
        return False
    return name.count(" ") <= 4
