"""Each tier must reach the right model in the right region, at the right price."""

import pytest

from src.config import settings
from src.llm import router


def test_each_tier_uses_its_own_model_and_region(monkeypatch):
    made = []
    monkeypatch.setattr(router, "ChatBedrockConverse", lambda **k: made.append(k))
    router.get_llm("reason")
    router.get_llm("fast")
    main, second = made
    assert (main["model"], main["region_name"]) == (settings.bedrock_model, settings.aws_region)
    assert (second["model"], second["region_name"]) == (settings.bedrock_second_model, settings.bedrock_second_region)


def test_cost_uses_each_models_own_price():
    million = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    assert router.cost_usd({"global.anthropic.claude-haiku-5-5": million}) == pytest.approx(0.66)
    assert router.cost_usd({"global.amazon.nova-2-lite-v1:0": million}) == pytest.approx(2.80)
    assert router.cost_usd({"something-new": million}) == pytest.approx(18.00)


def test_opposing_counsels_longest_possible_sources_fit_the_input_limit():
    """Regression: 11 passages broke the limit on the first real run."""
    import json
    from pathlib import Path

    path = Path("data/chunks.jsonl")
    if not path.exists():
        pytest.skip("corpus not built")
    sizes = sorted(len(json.loads(line)["text"]) for line in path.read_text(encoding="utf-8").splitlines() if line)
    room_for_case_and_prompt = 6_000
    router._check_size("x" * (sum(sizes[-settings.max_counter_chunks:]) + room_for_case_and_prompt))
