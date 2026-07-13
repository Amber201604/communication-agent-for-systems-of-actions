from __future__ import annotations

import os

import pytest

os.environ.setdefault("COMMS_ENV", "test")
os.environ.setdefault("COMMS_PM_BRIDGE_MODE", "noop")

from comms_agent.bridge.pm_bridge import NoopSink, PMBridge  # noqa: E402
from comms_agent.config import Settings  # noqa: E402
from comms_agent.extraction.extractor import Extractor  # noqa: E402
from comms_agent.llm.client import FakeLLM  # noqa: E402
from comms_agent.pipeline import CommsPipeline  # noqa: E402
from tests.cases import UseCase, canned_responder  # noqa: E402


@pytest.fixture
def test_settings() -> Settings:
    return Settings(env="test", pm_bridge_mode="noop")  # type: ignore[call-arg]


@pytest.fixture
def make_pipeline(test_settings: Settings):
    def _make(case: UseCase) -> CommsPipeline:
        llm = FakeLLM(responder=canned_responder(case))
        extractor = Extractor(llm, test_settings)
        bridge = PMBridge(sink=NoopSink(), settings=test_settings)
        return CommsPipeline(llm, settings=test_settings, extractor=extractor, bridge=bridge)

    return _make
