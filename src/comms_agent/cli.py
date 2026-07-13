"""Command-line entrypoint.

Examples
--------
    comms-agent email path/to/message.eml
    comms-agent audio --source-id log-2026-07-13 --text "finished the drywall..."
    comms-agent chat --platform wechat path/to/export.txt
"""

from __future__ import annotations

import argparse
import sys

from comms_agent.extraction.schema import SourceType
from comms_agent.pipeline import build_pipeline


def _read(path: str | None) -> str:
    if path is None or path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="comms-agent", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_email = sub.add_parser("email", help="Ingest a raw .eml message")
    p_email.add_argument("path", nargs="?", help="Path to .eml file, or '-' for stdin")

    p_audio = sub.add_parser("audio", help="Ingest a foreman audio log")
    p_audio.add_argument("--source-id", required=True)
    p_audio.add_argument("--text", help="Transcript text (skip transcription)")
    p_audio.add_argument("--audio-path", help="Path to an audio file to transcribe")

    p_chat = sub.add_parser("chat", help="Ingest a chat/meeting transcript")
    p_chat.add_argument("path", nargs="?", help="Path to transcript, or '-' for stdin")
    p_chat.add_argument("--source-id", default="chat")
    p_chat.add_argument(
        "--platform", default="wechat", choices=[s.value for s in SourceType]
    )

    args = parser.parse_args(argv)
    pipeline = build_pipeline()

    if args.cmd == "email":
        result = pipeline.ingest_email(_read(args.path))
    elif args.cmd == "audio":
        result = pipeline.ingest_audio(
            source_id=args.source_id, transcript=args.text, audio_path=args.audio_path
        )
    else:
        result = pipeline.ingest_chat(
            _read(args.path),
            source_id=args.source_id,
            platform=SourceType(args.platform),
        )

    print(result.event.model_dump_json(indent=2))
    print(f"\nDispatched {len(result.pm_events)} project-management event(s).", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
