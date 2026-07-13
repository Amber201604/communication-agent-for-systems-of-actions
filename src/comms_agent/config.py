"""Runtime configuration.

Settings are read from environment variables (and a local ``.env`` in dev).
Three deployment environments are supported via ``COMMS_ENV``: ``dev``,
``test`` and ``prod``. The only hard requirement in ``prod`` is a real
``OPENAI_API_KEY``; ``test`` runs fully offline against a fake LLM.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Env(str, Enum):
    dev = "dev"
    test = "test"
    prod = "prod"


class Difficulty(str, Enum):
    """Task difficulty. Drives model selection in :mod:`comms_agent.llm.router`."""

    light = "light"
    medium = "medium"
    heavy = "heavy"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COMMS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Env = Env.dev

    # OpenAI. Read without the COMMS_ prefix to match the conventional name.
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")

    # Model tiering. Difficulty -> concrete model id.
    model_light: str = "gpt-5.6-terra"
    model_medium: str = "gpt-5.6-sol"
    model_heavy: str = "gpt-5.6-luna"
    transcribe_model: str = "whisper-1"

    # Rolling summary thresholds (token-usage optimization).
    summary_trigger_tokens: int = 6000
    summary_keep_recent_turns: int = 6

    # Project-management bridge.
    pm_bridge_mode: str = "file"  # file | http | noop
    pm_bridge_url: str = "http://localhost:9000/events"
    pm_bridge_file: str = "data/pm_events.jsonl"
    pm_bridge_token: str = ""

    def model_for(self, difficulty: Difficulty) -> str:
        return {
            Difficulty.light: self.model_light,
            Difficulty.medium: self.model_medium,
            Difficulty.heavy: self.model_heavy,
        }[difficulty]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
