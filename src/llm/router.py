"""One place that decides which model answers which question.

1. TWO TIERS. Checking a quote and building a legal argument are not equally hard.
   "reason" (writing) runs on the main model, "fast" (searching, checking) on the
   second one. Each has its own region.

2. MODELS ARE CHOSEN IN .env, with no silent fallback. If half an eval run
   quietly came from a different model, its score would describe neither.

3. A PERSISTENT CACHE. Same prompt, same answer, no second bill. It is also what
   makes evals repeatable.

4. HARD TOKEN LIMITS, in and out, on every call (see config.py).
"""

from pathlib import Path

from botocore.config import Config
from langchain_aws import ChatBedrockConverse
from langchain_community.cache import SQLiteCache
from langchain_core.globals import set_llm_cache

from src.config import settings

Path(".cache").mkdir(exist_ok=True)
set_llm_cache(SQLiteCache(database_path=".cache/llm.db"))

TIMEOUT_SECONDS = 90
CHARS_PER_TOKEN = 3  # deliberately low, so the input limit errs on the safe side


def get_llm(tier: str = "reason"):
    """A chat model. tier="reason" for arguments, "fast" for reading and checking."""
    if tier not in ("reason", "fast"):
        raise ValueError(f"unknown tier {tier!r}; expected 'reason' or 'fast'")
    model, region = (
        (settings.bedrock_model, settings.aws_region) if tier == "reason"
        else (settings.bedrock_second_model, settings.bedrock_second_region)
    )
    # Claude's 5.x models reject a temperature setting; the others need 0 to stay steady.
    fixed = {} if "claude-haiku-5" in model else {"temperature": 0}
    return ChatBedrockConverse(
        model=model,
        region_name=region,
        max_tokens=(settings.max_output_tokens_reason if tier == "reason"
                    else settings.max_output_tokens_fast),
        # AWS's own client waits out throttling and network blips.
        config=Config(read_timeout=TIMEOUT_SECONDS, retries={"max_attempts": 5, "mode": "adaptive"}),
        **fixed,
    )


def _check_size(prompt: str, max_tokens: int | None = None) -> None:
    tokens = len(prompt) // CHARS_PER_TOKEN
    if tokens > (max_tokens or settings.max_input_tokens):
        raise ValueError(f"This case is too long to process (about {tokens:,} tokens).")


def invoke_text(llm, prompt: str) -> str:
    """Invoke a model and return plain text."""
    _check_size(prompt)
    return as_text(llm.invoke(prompt))


def ask(tier: str, schema, prompt: str, attempts: int = 2, max_tokens: int | None = None):
    """Invoke a model and get back a validated `schema` object.

    Every agent goes through here, which also makes it the one function the tests
    replace to run the whole graph without a network. max_tokens raises the input
    limit for one call.
    """
    _check_size(prompt, max_tokens)
    llm = get_llm(tier).with_structured_output(schema, include_raw=True)
    for _ in range(attempts):
        # A malformed reply is worth one more try. Real errors (bad key, no model
        # access, spent quota) are raised by invoke() and not retried here.
        #
        # ponytail: the cache would replay the same bad reply, so the retry says
        # something different. It also tells the model what went wrong.
        reply = llm.invoke(prompt)
        if reply["parsed"] is not None:
            return reply["parsed"]
        prompt += f"\n\nYour last reply did not fit the required format ({str(reply['parsing_error'])[:300]}). Try again."
    raise RuntimeError("The model did not return a usable answer.")


def as_text(message) -> str:
    """Plain text from a reply, whichever model produced it.

    Some return a string, others a list of blocks that can START with a thinking
    block, so taking the first one would return the wrong thing.
    """
    content = message.content
    if isinstance(content, str):
        return content.strip()
    return "".join(
        b if isinstance(b, str) else b.get("text", "") for b in content
    ).strip()


def cost_usd(usage: dict[str, dict]) -> float:
    """Cost of {model name: token counts}, each model at its own price."""
    prices = settings.model_prices
    total = 0.0
    for model, used in usage.items():
        price_in, price_out = next((p for name, p in prices.items() if name in model), max(prices.values()))
        total += used["input_tokens"] * price_in + used["output_tokens"] * price_out
    return total / 1_000_000
