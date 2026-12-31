"""Every tunable number in the system lives here. Nowhere else.

Why this matters more than it looks: on Day 2 the eval harness will sweep chunk
size and top-k to find better settings. If those numbers are scattered as magic
literals across six modules, that sweep is a refactor instead of a loop. One
settings object is the difference between "I tuned it" and "I guessed".
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Credentials (loaded from .env, never hardcoded) ---
    google_api_key: str = ""
    groq_api_key: str = ""
    langsmith_api_key: str = ""
    langsmith_tracing: bool = False
    langsmith_project: str = "crossfire"

    # --- Models ---
    # Two providers on purpose. Gemini handles the reasoning-heavy nodes
    # (Counsel, Opposing Counsel); Groq is fast and generous for the cheap
    # structured work (metadata extraction, query refinement). One provider
    # everywhere means one rate limit wall kills the whole demo.
    #
    # PIN EXACT VERSIONS. Aliases like "gemini-flash-latest" look convenient and
    # are a trap for this project specifically: the model silently changes under
    # you, and your eval scorecard from yesterday is no longer comparable to
    # today's. We set temperature=0 for reproducibility - floating the model
    # version would throw that away for nothing.
    #
    # These do get retired. When a 404 says a model is gone, ask the API what it
    # serves now rather than guessing:
    #   curl "https://generativelanguage.googleapis.com/v1beta/models?key=$KEY"
    #   curl https://api.groq.com/openai/v1/models -H "Authorization: Bearer $KEY"
    #
    # ROUTING, DECIDED BY MEASUREMENT (2026-12-31):
    #   gemini-3.8-flash : 60.4s -> 503 UNAVAILABLE (sustained, free tier)
    #   groq 120b        :  0.7s -> OK
    # Gemini's free tier was saturated, so Groq serves BOTH tiers and Gemini is
    # demoted to fallback. The two-tier design is unchanged - only which model
    # fills each slot. Re-measure before assuming this is still the right call.
    reason_model: str = "openai/gpt-oss-120b"  # arguments, rebuttals, judging
    fast_model: str = "openai/gpt-oss-20b"     # extraction, query rewriting
    fallback_model: str = "gemini-3.8-flash"   # different provider, so a Groq
                                               # outage does not kill everything

    # --- Vector store ---
    qdrant_url: str = "http://localhost:6333"
    collection_name: str = "judgments"
    embed_model: str = "BAAI/bge-small-en-v1.5"  # 384-dim, strong for its size
    embed_dim: int = 384

    # --- Chunking ---
    # 800/120 is a starting hypothesis, not a truth. Day 2 tests it against
    # recall@5. Too small and a chunk loses the context that makes it findable;
    # too large and the embedding averages away the specific thing you searched for.
    chunk_tokens: int = 800
    chunk_overlap: int = 120

    # --- Retrieval ---
    # Cast a wide net with cheap search (20 + 20), then let the expensive
    # reranker pick the best 5. Reranking 40 candidates is affordable;
    # reranking the whole corpus is not.
    top_k_dense: int = 20
    top_k_sparse: int = 20
    top_n_rerank: int = 5

    # --- Verifier ---
    # If fewer than 80% of claims are grounded, the brief goes back for another
    # research pass. max_retries is the thing standing between us and an
    # infinite loop that quietly burns the entire API quota.
    grounding_threshold: float = 0.8
    max_retries: int = 2

    # --- OCR ---
    # Below this many extracted characters, a page is almost certainly a scanned
    # image rather than real text, so it gets sent to Tesseract. Cheap heuristic,
    # and it beats running OCR on every page "just in case".
    ocr_char_threshold: int = 100
    tesseract_cmd: str = ""  # only needed if Tesseract is not on PATH


settings = Settings()
