"""Rolling-summary conversation memory.

Keeps a bounded, cheap-to-send view of a long conversation:

* the newest ``keep_recent`` turns are kept verbatim, and
* everything older is folded into a single running summary produced by the
  cheapest (``light``) model.

This caps the *variable* suffix of every prompt to a near-constant size, which
(a) bounds token cost as conversations grow and (b) keeps the cacheable static
prefix dominant. Compaction is triggered lazily whenever the estimated token
footprint crosses ``trigger_tokens``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from comms_agent.config import Settings, get_settings
from comms_agent.llm.client import LLMProtocol
from comms_agent.llm.tokens import count_message_tokens

_SUMMARY_SYSTEM = (
    "You maintain a running summary of a work conversation for a communication "
    "agent. Fold the PRIOR SUMMARY and the OLDER MESSAGES into one concise, "
    "factual summary. Preserve names, dates, commitments, decisions, task IDs "
    "and numbers exactly. Do not invent anything. Output only the summary."
)


@dataclass
class RollingSummary:
    llm: LLMProtocol
    settings: Settings = field(default_factory=get_settings)
    summary: str = ""
    turns: list[dict] = field(default_factory=list)

    @property
    def _model(self) -> str:
        return self.settings.model_light

    def add_turn(self, role: str, content: str) -> None:
        self.turns.append({"role": role, "content": content})
        self._maybe_compact()

    def add_user(self, content: str) -> None:
        self.add_turn("user", content)

    def add_assistant(self, content: str) -> None:
        self.add_turn("assistant", content)

    def _estimated_tokens(self) -> int:
        msgs = list(self.turns)
        if self.summary:
            msgs = [{"role": "system", "content": self.summary}] + msgs
        return count_message_tokens(msgs, model="gpt-4o")

    def _maybe_compact(self) -> None:
        if self._estimated_tokens() <= self.settings.summary_trigger_tokens:
            return
        keep = self.settings.summary_keep_recent_turns
        if len(self.turns) <= keep:
            return
        older = self.turns[:-keep] if keep else self.turns
        recent = self.turns[-keep:] if keep else []
        self.summary = self._summarize(older)
        self.turns = recent

    def _summarize(self, older: list[dict]) -> str:
        transcript = "\n".join(f"{m['role']}: {m['content']}" for m in older)
        payload = f"PRIOR SUMMARY:\n{self.summary or '(none)'}\n\nOLDER MESSAGES:\n{transcript}"
        result = self.llm.complete(
            [
                {"role": "system", "content": _SUMMARY_SYSTEM},
                {"role": "user", "content": payload},
            ],
            model=self._model,
        )
        return result.text.strip()

    def history(self) -> list[dict]:
        """Return the compact history to append after a static prompt prefix."""
        msgs: list[dict] = []
        if self.summary:
            msgs.append(
                {"role": "system", "content": f"Conversation summary so far:\n{self.summary}"}
            )
        msgs.extend(self.turns)
        return msgs
