from comms_agent.config import Settings
from comms_agent.llm.client import FakeLLM
from comms_agent.llm.rolling_summary import RollingSummary


def _settings(trigger: int, keep: int) -> Settings:
    return Settings(  # type: ignore[call-arg]
        env="test", summary_trigger_tokens=trigger, summary_keep_recent_turns=keep
    )


def test_no_compaction_below_trigger():
    rs = RollingSummary(llm=FakeLLM(), settings=_settings(100000, 4))
    for i in range(10):
        rs.add_user(f"message {i}")
    assert rs.summary == ""
    assert len(rs.turns) == 10


def test_compaction_folds_old_turns_into_summary():
    llm = FakeLLM(responder=lambda *_: "SUMMARY OF OLD TURNS")
    rs = RollingSummary(llm=llm, settings=_settings(trigger=50, keep=3))
    for i in range(30):
        rs.add_user("some fairly long message content number " + str(i))
    assert rs.summary == "SUMMARY OF OLD TURNS"
    assert len(rs.turns) <= 4  # keep window (+ at most the latest add)


def test_history_includes_summary_then_recent():
    llm = FakeLLM(responder=lambda *_: "RUNNING SUMMARY")
    rs = RollingSummary(llm=llm, settings=_settings(trigger=40, keep=2))
    for i in range(20):
        rs.add_user("a reasonably sized message to force compaction " + str(i))
    hist = rs.history()
    assert hist[0]["role"] == "system"
    assert "RUNNING SUMMARY" in hist[0]["content"]
    assert hist[-1]["role"] == "user"
