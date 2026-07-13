from comms_agent.llm.prefix_cache import PromptBuilder


def test_static_prefix_is_identical_across_payloads():
    b = PromptBuilder(system="ROLE", schema_text="SCHEMA", examples=[("in", "out")])
    m1 = b.build("payload one")
    m2 = b.build("payload two")
    # The system prefix (index 0) must be byte-identical for cache hits.
    assert m1[0] == m2[0]
    assert m1[-1]["content"] == "payload one"
    assert m2[-1]["content"] == "payload two"


def test_variable_content_is_last():
    b = PromptBuilder(system="ROLE")
    msgs = b.build("the payload", history=[{"role": "assistant", "content": "prior"}])
    assert msgs[0]["role"] == "system"
    assert msgs[-1]["role"] == "user"
    assert msgs[-1]["content"] == "the payload"


def test_prompt_cache_key_stable_and_prefix_sensitive():
    a = PromptBuilder(system="ROLE", schema_text="S")
    b = PromptBuilder(system="ROLE", schema_text="S")
    c = PromptBuilder(system="DIFFERENT", schema_text="S")
    assert a.prompt_cache_key() == b.prompt_cache_key()
    assert a.prompt_cache_key() != c.prompt_cache_key()


def test_is_cacheable_threshold():
    small = PromptBuilder(system="short")
    assert small.is_cacheable() is False
    big = PromptBuilder(system="word " * 2000)
    assert big.is_cacheable() is True
