"""Model routing by task difficulty.

The account exposes three ``gpt-5.6`` variants (``luna``, ``sol``, ``terra``).
Rather than hard-code a guess about their relative capability, we map an
abstract :class:`~comms_agent.config.Difficulty` onto a configurable model id
(see ``COMMS_MODEL_*`` env vars). Defaults:

* ``light``  -> ``gpt-5.6-terra``  (classification, routing, short extraction)
* ``medium`` -> ``gpt-5.6-sol``    (thread/transcript extraction with citations)
* ``heavy``  -> ``gpt-5.6-luna``   (cross-thread reasoning, plan reconciliation)
"""

from __future__ import annotations

from comms_agent.config import Difficulty, Settings, get_settings

# Which difficulty each processing task defaults to. Kept in one place so the
# cost/latency posture of the whole system can be reasoned about at a glance.
TASK_DIFFICULTY: dict[str, Difficulty] = {
    "classify": Difficulty.light,
    "route": Difficulty.light,
    "summarize": Difficulty.light,
    "email_extract": Difficulty.medium,
    "audio_extract": Difficulty.medium,
    "chat_extract": Difficulty.medium,
    "action_items": Difficulty.medium,
    "cross_thread": Difficulty.heavy,
    "plan_reconcile": Difficulty.heavy,
    "ask": Difficulty.medium,
}


class ModelRouter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def difficulty_for(self, task: str) -> Difficulty:
        return TASK_DIFFICULTY.get(task, Difficulty.medium)

    def model_for_task(self, task: str) -> str:
        return self.settings.model_for(self.difficulty_for(task))

    def model_for(self, difficulty: Difficulty) -> str:
        return self.settings.model_for(difficulty)
