"""LLM client abstraction.

Defines a small :class:`LLMProtocol` so the rest of the codebase never imports
the OpenAI SDK directly. Two implementations are provided:

* :class:`LLMClient` -- talks to the real OpenAI Chat Completions API, tracks
  token usage (including prefix-cache hits), and forwards a ``prompt_cache_key``.
* :class:`FakeLLM` -- a deterministic, offline stand-in used by the test suite
  and by ``COMMS_ENV=test`` so nothing hits the network.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from comms_agent.config import Settings, get_settings
from comms_agent.llm.tokens import count_message_tokens


@dataclass
class ChatMessage:
    role: str
    content: str

    def as_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass
class UsageStats:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    reasoning_tokens: int = 0
    requests: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    @property
    def cache_hit_rate(self) -> float:
        return (self.cached_tokens / self.prompt_tokens) if self.prompt_tokens else 0.0

    def add(self, other: UsageStats) -> None:
        self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens
        self.cached_tokens += other.cached_tokens
        self.reasoning_tokens += other.reasoning_tokens
        self.requests += other.requests


@dataclass
class CompletionResult:
    text: str
    model: str
    usage: UsageStats = field(default_factory=UsageStats)


@runtime_checkable
class LLMProtocol(Protocol):
    def complete(
        self,
        messages: list[dict],
        *,
        model: str,
        json_mode: bool = False,
        max_completion_tokens: int | None = None,
        prompt_cache_key: str | None = None,
    ) -> CompletionResult: ...


class LLMClient:
    """Thin wrapper over ``openai.OpenAI`` with usage accounting."""

    def __init__(self, settings: Settings | None = None, client: Any = None) -> None:
        self.settings = settings or get_settings()
        self.totals = UsageStats()
        if client is not None:
            self._client = client
        else:
            from openai import OpenAI

            if not self.settings.openai_api_key:
                raise RuntimeError(
                    "OPENAI_API_KEY is not set; cannot construct a live LLMClient."
                )
            self._client = OpenAI(api_key=self.settings.openai_api_key)

    def complete(
        self,
        messages: list[dict],
        *,
        model: str,
        json_mode: bool = False,
        max_completion_tokens: int | None = None,
        prompt_cache_key: str | None = None,
    ) -> CompletionResult:
        kwargs: dict[str, Any] = {"model": model, "messages": messages}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if max_completion_tokens is not None:
            kwargs["max_completion_tokens"] = max_completion_tokens
        if prompt_cache_key is not None:
            kwargs["prompt_cache_key"] = prompt_cache_key

        try:
            resp = self._client.chat.completions.create(**kwargs)
        except TypeError:
            # Older SDKs reject prompt_cache_key as a top-level kwarg.
            kwargs.pop("prompt_cache_key", None)
            resp = self._client.chat.completions.create(**kwargs)

        usage = _usage_from_response(resp)
        self.totals.add(usage)
        text = resp.choices[0].message.content or ""
        return CompletionResult(text=text, model=model, usage=usage)


def _usage_from_response(resp: Any) -> UsageStats:
    u = getattr(resp, "usage", None)
    if u is None:
        return UsageStats(requests=1)
    prompt = getattr(u, "prompt_tokens", 0) or 0
    completion = getattr(u, "completion_tokens", 0) or 0
    cached = 0
    reasoning = 0
    ptd = getattr(u, "prompt_tokens_details", None)
    if ptd is not None:
        cached = getattr(ptd, "cached_tokens", 0) or 0
    ctd = getattr(u, "completion_tokens_details", None)
    if ctd is not None:
        reasoning = getattr(ctd, "reasoning_tokens", 0) or 0
    return UsageStats(
        prompt_tokens=prompt,
        completion_tokens=completion,
        cached_tokens=cached,
        reasoning_tokens=reasoning,
        requests=1,
    )


class FakeLLM:
    """Deterministic offline LLM for tests and ``COMMS_ENV=test``.

    ``responder`` maps the final user message to a canned reply. If it returns
    ``None`` (or is absent) the client echoes a minimal JSON object so callers
    exercising ``json_mode`` still get parseable output.
    """

    def __init__(self, responder: Any = None) -> None:
        self.responder = responder
        self.calls: list[dict] = []
        self.totals = UsageStats()

    def complete(
        self,
        messages: list[dict],
        *,
        model: str,
        json_mode: bool = False,
        max_completion_tokens: int | None = None,
        prompt_cache_key: str | None = None,
    ) -> CompletionResult:
        self.calls.append(
            {
                "messages": messages,
                "model": model,
                "json_mode": json_mode,
                "prompt_cache_key": prompt_cache_key,
            }
        )
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"), ""
        )
        text: str | None = None
        if self.responder is not None:
            text = self.responder(last_user, messages)
        if text is None:
            text = "{}" if json_mode else "OK"

        prompt_tokens = count_message_tokens(messages, model="gpt-4o")
        usage = UsageStats(
            prompt_tokens=prompt_tokens,
            completion_tokens=count_message_tokens([{"content": text}], model="gpt-4o"),
            requests=1,
        )
        self.totals.add(usage)
        return CompletionResult(text=text, model=model, usage=usage)
