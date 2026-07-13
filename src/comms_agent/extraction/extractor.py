"""LLM-backed structured extraction.

Turns raw communication text into a validated :class:`CommunicationEvent`.
Prompt assembly goes through :class:`PromptBuilder` so the instruction/schema/
example prefix is cache-stable and only the per-message payload varies.
"""

from __future__ import annotations

import json
from datetime import date

from pydantic import ValidationError

from comms_agent.config import Settings, get_settings
from comms_agent.extraction.prompts import EXAMPLES, OUTPUT_CONTRACT, SYSTEM_INSTRUCTIONS
from comms_agent.extraction.schema import CommunicationEvent, SourceType
from comms_agent.llm.client import LLMProtocol
from comms_agent.llm.prefix_cache import PromptBuilder
from comms_agent.llm.router import ModelRouter

_TASK_BY_SOURCE = {
    SourceType.email: "email_extract",
    SourceType.audio_log: "audio_extract",
    SourceType.wechat: "chat_extract",
    SourceType.teams: "chat_extract",
    SourceType.zoom: "chat_extract",
}


class Extractor:
    def __init__(
        self,
        llm: LLMProtocol,
        settings: Settings | None = None,
        router: ModelRouter | None = None,
    ) -> None:
        self.llm = llm
        self.settings = settings or get_settings()
        self.router = router or ModelRouter(self.settings)
        self._builder = PromptBuilder(
            system=SYSTEM_INSTRUCTIONS,
            schema_text=OUTPUT_CONTRACT,
            examples=EXAMPLES,
        )

    def extract(
        self,
        text: str,
        *,
        source_type: SourceType,
        source_id: str,
        reference_date: date | None = None,
    ) -> CommunicationEvent:
        ref = reference_date or date.today()
        payload = (
            f"REFERENCE_DATE: {ref.isoformat()}\n"
            f"SOURCE_TYPE: {source_type.value}\n"
            f"SOURCE_ID: {source_id}\n"
            f"CONTENT:\n{text}"
        )
        messages = self._builder.build(payload)
        task = _TASK_BY_SOURCE.get(source_type, "chat_extract")
        model = self.router.model_for_task(task)

        result = self.llm.complete(
            messages,
            model=model,
            json_mode=True,
            prompt_cache_key=self._builder.prompt_cache_key(),
        )
        return self._parse(result.text, source_type=source_type, source_id=source_id)

    def _parse(
        self, raw: str, *, source_type: SourceType, source_id: str
    ) -> CommunicationEvent:
        data = _loads_lenient(raw)
        if data is None:
            return CommunicationEvent(
                source_type=source_type,
                source_id=source_id,
                summary="Extraction failed: model did not return valid JSON.",
                confidence=0.0,
                needs_review=True,
            )
        # Never trust the model for provenance fields.
        data["source_type"] = source_type.value
        data["source_id"] = source_id
        try:
            return CommunicationEvent.model_validate(data)
        except ValidationError:
            return CommunicationEvent(
                source_type=source_type,
                source_id=source_id,
                summary="Extraction produced JSON that failed schema validation.",
                confidence=0.0,
                needs_review=True,
            )


def _loads_lenient(raw: str) -> dict | None:
    raw = raw.strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        pass
    # Recover a JSON object embedded in surrounding text.
    start, end = raw.find("{"), raw.rfind("}")
    if 0 <= start < end:
        try:
            obj = json.loads(raw[start : end + 1])
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None
    return None
