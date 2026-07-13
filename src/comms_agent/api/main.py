"""FastAPI service exposing the communication agent.

Endpoints
---------
* ``GET  /health``          liveness + active model tiers
* ``POST /ingest/email``    raw RFC 5322 message(s) -> structured event + PM events
* ``POST /ingest/audio``    foreman transcript (or uploaded audio) -> event
* ``POST /ingest/chat``     WeChat/Teams/Zoom transcript -> event
* ``GET  /usage``           cumulative token usage + prefix-cache hit rate
"""

from __future__ import annotations

from datetime import date

from fastapi import FastAPI, File, Form, UploadFile
from pydantic import BaseModel

from comms_agent.config import get_settings
from comms_agent.extraction.schema import CommunicationEvent, SourceType
from comms_agent.llm.client import LLMClient
from comms_agent.pipeline import IngestResult, build_pipeline


class EmailIngest(BaseModel):
    messages: list[str]
    reference_date: date | None = None


class AudioIngest(BaseModel):
    source_id: str
    transcript: str
    speaker: str = "foreman"
    recorded_on: str = ""
    reference_date: date | None = None


class ChatIngest(BaseModel):
    text: str
    source_id: str = "chat"
    platform: SourceType = SourceType.wechat
    reference_date: date | None = None


class IngestResponse(BaseModel):
    event: CommunicationEvent
    pm_event_count: int


def _response(result: IngestResult) -> IngestResponse:
    return IngestResponse(event=result.event, pm_event_count=len(result.pm_events))


def create_app() -> FastAPI:
    app = FastAPI(title="Communication Agent for Systems of Actions", version="0.1.0")
    pipeline = build_pipeline()

    @app.get("/health")
    def health() -> dict:
        s = get_settings()
        return {
            "status": "ok",
            "env": s.env.value,
            "models": {"light": s.model_light, "medium": s.model_medium, "heavy": s.model_heavy},
        }

    @app.get("/usage")
    def usage() -> dict:
        llm = pipeline.llm
        totals = getattr(llm, "totals", None)
        if totals is None:
            return {"available": False}
        return {
            "available": True,
            "requests": totals.requests,
            "prompt_tokens": totals.prompt_tokens,
            "completion_tokens": totals.completion_tokens,
            "cached_tokens": totals.cached_tokens,
            "reasoning_tokens": totals.reasoning_tokens,
            "cache_hit_rate": round(totals.cache_hit_rate, 4),
            "live": isinstance(llm, LLMClient),
        }

    @app.post("/ingest/email", response_model=IngestResponse)
    def ingest_email(body: EmailIngest) -> IngestResponse:
        return _response(
            pipeline.ingest_email(body.messages, reference_date=body.reference_date)
        )

    @app.post("/ingest/audio", response_model=IngestResponse)
    async def ingest_audio(
        source_id: str = Form(...),
        transcript: str | None = Form(None),
        speaker: str = Form("foreman"),
        recorded_on: str = Form(""),
        file: UploadFile | None = File(None),
    ) -> IngestResponse:
        audio_path = None
        if file is not None:
            import tempfile
            from pathlib import Path

            suffix = Path(file.filename or "audio.wav").suffix or ".wav"
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
            tmp.write(await file.read())
            tmp.close()
            audio_path = tmp.name
        return _response(
            pipeline.ingest_audio(
                source_id=source_id,
                transcript=transcript,
                audio_path=audio_path,
                speaker=speaker,
                recorded_on=recorded_on,
            )
        )

    @app.post("/ingest/chat", response_model=IngestResponse)
    def ingest_chat(body: ChatIngest) -> IngestResponse:
        return _response(
            pipeline.ingest_chat(
                body.text,
                source_id=body.source_id,
                platform=body.platform,
                reference_date=body.reference_date,
            )
        )

    return app


app = create_app()
