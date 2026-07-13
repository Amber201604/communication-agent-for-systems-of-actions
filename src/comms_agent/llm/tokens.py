"""Token counting helpers.

Uses ``tiktoken`` when a matching encoding is available and falls back to a
conservative character-based heuristic otherwise (newer model families are
often unknown to the installed tiktoken version).
"""

from __future__ import annotations

from functools import lru_cache

try:  # pragma: no cover - import guard
    import tiktoken
except Exception:  # pragma: no cover
    tiktoken = None  # type: ignore[assignment]

_FALLBACK_ENCODING = "cl100k_base"


@lru_cache
def _encoder(model: str):  # noqa: ANN202 - external type
    if tiktoken is None:
        return None
    try:
        return tiktoken.encoding_for_model(model)
    except Exception:
        try:
            return tiktoken.get_encoding(_FALLBACK_ENCODING)
        except Exception:
            return None


def count_tokens(text: str, model: str = "gpt-4o") -> int:
    """Return the token count for ``text`` under ``model``.

    Falls back to ``ceil(len/4)`` when no encoder is available, which slightly
    over-estimates for English and is safe for budget checks.
    """
    if not text:
        return 0
    enc = _encoder(model)
    if enc is None:
        return -(-len(text) // 4)
    return len(enc.encode(text))


def count_message_tokens(messages: list[dict], model: str = "gpt-4o") -> int:
    """Approximate the token count of a chat ``messages`` array.

    Adds a small per-message overhead to mirror the chat format framing.
    """
    total = 0
    for msg in messages:
        total += 3  # per-message framing overhead
        content = msg.get("content") or ""
        if isinstance(content, list):  # multi-part content
            content = " ".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        total += count_tokens(str(content), model)
    return total + 3
