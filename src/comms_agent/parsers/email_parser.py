"""Email ingestion: MIME parsing, thread reconstruction, quote deduplication.

The output is a compact, speaker-attributed context string plus structural
metadata. Deduplicating quoted replies is what keeps token usage sane: a
20-message thread otherwise repeats its own history 4-5x. Every message's
``From:`` header is preserved so downstream extraction can attribute
first-person commitments correctly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from email import message_from_string, policy
from email.utils import getaddresses, parsedate_to_datetime

# Delimiters that introduce quoted / forwarded content.
_QUOTE_DELIMITERS = [
    re.compile(r"^\s*On .+ wrote:\s*$"),
    re.compile(r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$", re.IGNORECASE),
    re.compile(r"^\s*-{2,}\s*Forwarded message\s*-{2,}\s*$", re.IGNORECASE),
    re.compile(r"^\s*From:\s.+", re.IGNORECASE),
    re.compile(r"^_{5,}\s*$"),
]
_SIGNATURE_DELIM = re.compile(r"^--\s*$")


@dataclass
class EmailMessage:
    message_id: str
    in_reply_to: str
    references: list[str]
    sender: str
    to: list[str]
    cc: list[str]
    date: str
    subject: str
    body: str
    unique_body: str = ""


@dataclass
class EmailThread:
    messages: list[EmailMessage]
    participants: dict[str, str] = field(default_factory=dict)  # email -> display name

    @property
    def root_subject(self) -> str:
        return self.messages[0].subject if self.messages else ""

    def context_text(self) -> str:
        """Speaker-attributed, deduplicated text for the extractor."""
        blocks = []
        for m in self.messages:
            body = m.unique_body or m.body
            blocks.append(
                f"[message_id={m.message_id or 'n/a'}] "
                f"From: {m.sender} | Date: {m.date}\n{body.strip()}"
            )
        return "\n\n---\n\n".join(blocks)


def _addr_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [addr for _, addr in getaddresses([raw]) if addr]


def parse_raw_email(raw: str) -> EmailMessage:
    """Parse a single RFC 5322 message string into an :class:`EmailMessage`."""
    msg = message_from_string(raw, policy=policy.default)
    body = _extract_body(msg)
    refs = (msg["References"] or "").split()
    try:
        date_str = (
            parsedate_to_datetime(msg["Date"]).isoformat() if msg["Date"] else (msg["Date"] or "")
        )
    except (TypeError, ValueError):
        date_str = msg["Date"] or ""
    return EmailMessage(
        message_id=(msg["Message-ID"] or "").strip(),
        in_reply_to=(msg["In-Reply-To"] or "").strip(),
        references=refs,
        sender=(msg["From"] or "").strip(),
        to=_addr_list(msg["To"]),
        cc=_addr_list(msg["CC"]),
        date=date_str,
        subject=(msg["Subject"] or "").strip(),
        body=body,
    )


def _extract_body(msg) -> str:  # noqa: ANN001 - email.message.Message
    if msg.is_multipart():
        # Prefer text/plain; fall back to a naive HTML strip.
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not _is_attachment(part):
                return part.get_content()
        for part in msg.walk():
            if part.get_content_type() == "text/html" and not _is_attachment(part):
                return _html_to_text(part.get_content())
        return ""
    content = msg.get_content()
    if msg.get_content_type() == "text/html":
        return _html_to_text(content)
    return content


def _is_attachment(part) -> bool:  # noqa: ANN001
    return (part.get("Content-Disposition") or "").strip().lower().startswith("attachment")


def _html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def strip_quoted_content(body: str) -> str:
    """Drop quoted/forwarded history and signatures from a reply body.

    Handles prefix quoting (``>``), ``On ... wrote:`` intros, Outlook
    ``-----Original Message-----`` delimiters and ``-- `` signature markers.
    """
    lines = body.splitlines()
    kept: list[str] = []
    for line in lines:
        if _SIGNATURE_DELIM.match(line):
            break
        if any(delim.match(line) for delim in _QUOTE_DELIMITERS):
            break
        if line.lstrip().startswith(">"):
            continue
        kept.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def reconstruct_thread(messages: list[EmailMessage]) -> EmailThread:
    """Order messages chronologically and populate ``unique_body`` + participants."""
    ordered = sorted(messages, key=lambda m: m.date or "")
    participants: dict[str, str] = {}
    for m in ordered:
        m.unique_body = strip_quoted_content(m.body)
        for _name, addr in getaddresses([m.sender]):
            if addr:
                display = _name or addr
                participants.setdefault(addr, display)
    return EmailThread(messages=ordered, participants=participants)
