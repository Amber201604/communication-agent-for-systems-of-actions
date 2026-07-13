"""Foreman audio-log ingestion.

A foreman records a short daily voice note ("finished the level-2 drywall,
concrete pour slipped to Thursday, need two more laborers"). We transcribe it
with a Whisper-family model and hand the transcript to the extractor, which
pulls out completion updates, delays and action items.

The :class:`Transcriber` is optional: tests and ``COMMS_ENV=test`` pass a
transcript string directly, so no audio backend is required offline.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from comms_agent.config import Settings, get_settings

SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".mp4", ".mov", ".webm"}


@dataclass
class AudioLog:
    source_id: str
    transcript: str
    speaker: str = "foreman"
    recorded_on: str = ""

    def context_text(self) -> str:
        header = f"Foreman daily audio log (speaker: {self.speaker}"
        if self.recorded_on:
            header += f", recorded {self.recorded_on}"
        header += ")"
        return f"{header}\nTranscript:\n{self.transcript.strip()}"


class Transcriber:
    """Wraps OpenAI audio transcription. Injectable for tests."""

    def __init__(self, settings: Settings | None = None, client: Any = None) -> None:
        self.settings = settings or get_settings()
        self._client = client

    def _ensure_client(self) -> Any:
        if self._client is None:
            from openai import OpenAI

            if not self.settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY is not set; cannot transcribe audio.")
            self._client = OpenAI(api_key=self.settings.openai_api_key)
        return self._client

    def transcribe(self, audio_path: str | Path) -> str:
        path = Path(audio_path)
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported audio extension: {path.suffix}")
        if not path.exists():
            raise FileNotFoundError(path)
        client = self._ensure_client()
        with path.open("rb") as fh:
            resp = client.audio.transcriptions.create(
                model=self.settings.transcribe_model, file=fh
            )
        return getattr(resp, "text", "") or ""


def parse_audio_log(
    *,
    source_id: str,
    transcript: str | None = None,
    audio_path: str | Path | None = None,
    transcriber: Transcriber | None = None,
    speaker: str = "foreman",
    recorded_on: str = "",
) -> AudioLog:
    """Build an :class:`AudioLog` from either a transcript or an audio file."""
    if transcript is None:
        if audio_path is None:
            raise ValueError("Provide either transcript or audio_path.")
        transcriber = transcriber or Transcriber()
        transcript = transcriber.transcribe(audio_path)
    return AudioLog(
        source_id=source_id,
        transcript=transcript,
        speaker=speaker,
        recorded_on=recorded_on,
    )
