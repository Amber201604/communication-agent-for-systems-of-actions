"""Prompt assembly optimized for OpenAI automatic prefix caching.

OpenAI caches the longest *stable prefix* of the messages array (surfaced as
``usage.prompt_tokens_details.cached_tokens``). Cache hits require the prefix
to be byte-for-byte identical across calls, so the golden rule is:

    put everything static FIRST, put everything variable LAST.

:class:`PromptBuilder` enforces that ordering. All static content (role
instructions, the output JSON schema, and few-shot examples) is concatenated
into a single leading ``system`` message whose text never changes for a given
builder; only the trailing ``user`` message carries the per-request payload.
It also derives a stable ``prompt_cache_key`` (a hash of the static prefix) so
repeated requests are routed to the same cache-warm worker.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from comms_agent.llm.tokens import count_tokens

# OpenAI only begins caching once the stable prefix reaches this size. Below it
# there is no benefit; we surface a flag so callers can pad or merge prompts.
MIN_CACHEABLE_PREFIX_TOKENS = 1024


@dataclass
class PromptBuilder:
    """Builds a cache-friendly chat ``messages`` array.

    Parameters
    ----------
    system:
        Stable role/instruction text. Never interpolate per-request data here.
    schema_text:
        Optional JSON schema / output-contract text. Static; part of the prefix.
    examples:
        Optional few-shot ``(user, assistant)`` pairs. Static; part of the prefix.
    """

    system: str
    schema_text: str = ""
    examples: list[tuple[str, str]] = field(default_factory=list)

    def _static_prefix_text(self) -> str:
        parts = [self.system.strip()]
        if self.schema_text.strip():
            parts.append("# Output contract\n" + self.schema_text.strip())
        for i, (u, a) in enumerate(self.examples, 1):
            parts.append(f"# Example {i}\nInput:\n{u.strip()}\nOutput:\n{a.strip()}")
        return "\n\n".join(parts)

    def prompt_cache_key(self) -> str:
        digest = hashlib.sha256(self._static_prefix_text().encode("utf-8")).hexdigest()
        return f"comms-agent:{digest[:16]}"

    def prefix_tokens(self, model: str = "gpt-4o") -> int:
        return count_tokens(self._static_prefix_text(), model)

    def is_cacheable(self, model: str = "gpt-4o") -> bool:
        return self.prefix_tokens(model) >= MIN_CACHEABLE_PREFIX_TOKENS

    def build(self, user_payload: str, history: list[dict] | None = None) -> list[dict]:
        """Return messages ordered ``[static system, *history, variable user]``.

        ``history`` (e.g. a rolling summary + recent turns) is placed after the
        static prefix so the prefix stays identical across requests.
        """
        messages: list[dict] = [{"role": "system", "content": self._static_prefix_text()}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_payload})
        return messages
