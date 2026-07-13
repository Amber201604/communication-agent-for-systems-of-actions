from comms_agent.config import Difficulty, Settings
from comms_agent.llm.router import ModelRouter


def _settings() -> Settings:
    return Settings(  # type: ignore[call-arg]
        env="test",
        model_light="gpt-5.6-terra",
        model_medium="gpt-5.6-sol",
        model_heavy="gpt-5.6-luna",
    )


def test_difficulty_mapping_defaults():
    r = ModelRouter(_settings())
    assert r.difficulty_for("classify") == Difficulty.light
    assert r.difficulty_for("email_extract") == Difficulty.medium
    assert r.difficulty_for("plan_reconcile") == Difficulty.heavy
    assert r.difficulty_for("unknown_task") == Difficulty.medium


def test_model_selection_by_task():
    r = ModelRouter(_settings())
    assert r.model_for_task("classify") == "gpt-5.6-terra"
    assert r.model_for_task("email_extract") == "gpt-5.6-sol"
    assert r.model_for_task("cross_thread") == "gpt-5.6-luna"


def test_model_for_difficulty():
    r = ModelRouter(_settings())
    assert r.model_for(Difficulty.heavy) == "gpt-5.6-luna"
