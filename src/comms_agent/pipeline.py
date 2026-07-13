"""End-to-end orchestration.

Wires parsers -> extractor -> project-management bridge. Each ``ingest_*``
method returns the structured :class:`CommunicationEvent` and the list of
:class:`PMEvent` that were dispatched, so callers (CLI, API, tests) get full
visibility into what the downstream planner will receive.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from comms_agent.bridge.pm_bridge import PMBridge, PMEvent
from comms_agent.config import Env, Settings, get_settings
from comms_agent.extraction.extractor import Extractor
from comms_agent.extraction.schema import CommunicationEvent, SourceType
from comms_agent.llm.client import FakeLLM, LLMClient, LLMProtocol
from comms_agent.parsers.audio_parser import Transcriber, parse_audio_log
from comms_agent.parsers.chat_parser import parse_chat
from comms_agent.parsers.email_parser import parse_raw_email, reconstruct_thread


@dataclass
class IngestResult:
    event: CommunicationEvent
    pm_events: list[PMEvent]


class CommsPipeline:
    def __init__(
        self,
        llm: LLMProtocol,
        *,
        settings: Settings | None = None,
        bridge: PMBridge | None = None,
        extractor: Extractor | None = None,
        transcriber: Transcriber | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm
        self.extractor = extractor or Extractor(llm, self.settings)
        self.bridge = bridge or PMBridge(settings=self.settings)
        self.transcriber = transcriber

    def _finish(self, event: CommunicationEvent) -> IngestResult:
        pm_events = self.bridge.dispatch(event)
        return IngestResult(event=event, pm_events=pm_events)

    def ingest_email(
        self,
        raw_messages: str | list[str],
        *,
        reference_date: date | None = None,
    ) -> IngestResult:
        raws = [raw_messages] if isinstance(raw_messages, str) else list(raw_messages)
        thread = reconstruct_thread([parse_raw_email(r) for r in raws])
        source_id = thread.messages[0].message_id or "email-thread"
        event = self.extractor.extract(
            thread.context_text(),
            source_type=SourceType.email,
            source_id=source_id,
            reference_date=reference_date,
        )
        return self._finish(event)

    def ingest_audio(
        self,
        *,
        source_id: str,
        transcript: str | None = None,
        audio_path: str | Path | None = None,
        speaker: str = "foreman",
        recorded_on: str = "",
        reference_date: date | None = None,
    ) -> IngestResult:
        log = parse_audio_log(
            source_id=source_id,
            transcript=transcript,
            audio_path=audio_path,
            transcriber=self.transcriber,
            speaker=speaker,
            recorded_on=recorded_on,
        )
        event = self.extractor.extract(
            log.context_text(),
            source_type=SourceType.audio_log,
            source_id=source_id,
            reference_date=reference_date,
        )
        return self._finish(event)

    def ingest_chat(
        self,
        text: str,
        *,
        source_id: str,
        platform: SourceType,
        reference_date: date | None = None,
    ) -> IngestResult:
        transcript = parse_chat(text, source_id=source_id, platform=platform)
        event = self.extractor.extract(
            transcript.context_text(),
            source_type=platform,
            source_id=source_id,
            reference_date=reference_date,
        )
        return self._finish(event)


def build_llm(settings: Settings | None = None) -> LLMProtocol:
    """Return a live client in dev/prod and an offline :class:`FakeLLM` in test."""
    settings = settings or get_settings()
    if settings.env == Env.test or not settings.openai_api_key:
        return FakeLLM()
    return LLMClient(settings)


def build_pipeline(
    settings: Settings | None = None, llm: LLMProtocol | None = None
) -> CommsPipeline:
    settings = settings or get_settings()
    return CommsPipeline(llm or build_llm(settings), settings=settings)
