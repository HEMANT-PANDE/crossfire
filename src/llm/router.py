"""One place that decides which model answers which question.

Three ideas here, all of which you should be able to defend:

1. TWO TIERS, NOT ONE MODEL. Extracting a case title from a header and
   constructing a legal counter-argument are not the same difficulty, and paying
   reasoning-model latency for the first one is waste. `tier="fast"` goes to
   Groq (very fast, generous free limits), `tier="reason"` goes to Gemini.

2. AUTOMATIC FALLBACK. Each tier's second choice is the other provider. When
   Gemini's free quota runs out mid-demo, the call transparently retries on
   Groq instead of raising. `.with_fallbacks()` is one line and it is the
   difference between a demo that survives and one that dies on stage.

3. A PERSISTENT CACHE. Identical prompt in, cached response out, across process
   restarts. We will run the eval suite many times over the same 15 questions;
   without this, every run re-bills every call and burns free-tier quota on
   answers we already have. SQLite on disk, three lines, no custom code.

Also note temperature=0 everywhere. Evaluation requires that the same input
produces the same output - otherwise you cannot tell whether a score moved
because of your change or because the model felt different today.
"""

from pathlib import Path

from langchain_community.cache import SQLiteCache
from langchain_core.globals import set_llm_cache
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from src.config import settings

Path(".cache").mkdir(exist_ok=True)
set_llm_cache(SQLiteCache(database_path=".cache/llm.db"))


# Fail fast, then fall over.
#
# Both provider SDKs retry internally with backoff (Google's defaults to 6
# attempts). On a 503 that means the client grinds for over two minutes before
# LangChain's fallback is even consulted - so the backup provider we added for
# exactly this situation never gets a turn until the user has given up.
#
# Capping retries at 2 inverts that: one quick retry for a genuine blip, then
# hand off to the other provider immediately. Measured on a live 503: ~2 min
# before, a few seconds after.
MAX_RETRIES = 1
TIMEOUT_SECONDS = 15


def _gemini(model: str):
    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=settings.google_api_key,
        temperature=0,
        max_retries=MAX_RETRIES,
        timeout=TIMEOUT_SECONDS,
    )


def _groq(model: str):
    return ChatGroq(
        model=model,
        api_key=settings.groq_api_key,
        temperature=0,
        max_retries=MAX_RETRIES,
        timeout=TIMEOUT_SECONDS,
    )


def as_text(message) -> str:
    """Get plain text out of a model response, whatever provider produced it.

    Providers disagree about the shape of `.content`:
      Groq      -> a plain string
      Gemini 3.x -> a LIST of content blocks (text, thought signatures, ...)

    Since any call can transparently fail over from one provider to the other,
    the shape is not knowable at the call site. Normalising in one place means
    the rest of the codebase never has to care - and we avoid a bug that would
    only ever appear when the fallback fires, which is the worst possible time
    to discover it.
    """
    content = message.content
    if isinstance(content, str):
        return content.strip()

    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and "text" in block:
            parts.append(block["text"])
    return "".join(parts).strip()


def get_llm(tier: str = "reason"):
    """Return a chat model for the given tier, backed by the other provider.

    tier="reason" -> Groq 120b  (argument construction, rebuttals, judging)
    tier="fast"   -> Groq 20b   (metadata extraction, query rewriting)

    Both fall back to Gemini. Keeping the backup on a DIFFERENT PROVIDER is the
    point: a bigger Groq model is no help when Groq itself is the thing that is
    down. Redundancy within one vendor is not redundancy.
    """
    if tier == "reason":
        primary = _groq(settings.reason_model)
    elif tier == "fast":
        primary = _groq(settings.fast_model)
    else:
        raise ValueError(f"unknown tier {tier!r}; expected 'reason' or 'fast'")

    return primary.with_fallbacks([_gemini(settings.fallback_model)])
