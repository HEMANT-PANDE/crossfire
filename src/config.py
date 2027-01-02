"""Every tunable number in the system lives here. Nowhere else.

Why this matters more than it looks: on Day 2 the eval harness will sweep chunk
size and top-k to find better settings. If those numbers are scattered as magic
literals across six modules, that sweep is a refactor instead of a loop. One
settings object is the difference between "I tuned it" and "I guessed".
"""

from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# AWS and LangSmith read os.environ, not our Settings object, so .env has to be
# loaded for real. Variables already set in the shell win.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Credentials (loaded from .env, never hardcoded) ---
    aws_bearer_token_bedrock: str = ""  # Bedrock API key
    langsmith_api_key: str = ""
    langsmith_tracing: bool = False
    langsmith_project: str = "crossfire"

    # --- Models ---
    # Two Bedrock models, each in its own region. The main one writes arguments and
    # rebuttals. The second searches and checks, so claims are not judged by the model
    # that wrote them.
    #
    # PIN EXACT MODELS. A floating alias changes under you, and yesterday's
    # scorecard is then no longer comparable to today's.
    aws_region: str = "ap-south-1"
    bedrock_model: str = "global.anthropic.claude-haiku-5-5"
    bedrock_second_model: str = "global.amazon.nova-2-lite-v1:0"
    bedrock_second_region: str = "us-east-1"

    # --- Uploaded PDFs (see src/storage.py). Empty bucket = do not keep them. ---
    s3_bucket: str = ""
    s3_region: str = ""  # only if the bucket is not in aws_region

    # Dollars per million tokens (input, output), matched by name. Used to report what
    # each brief cost. A model missing from here is charged at the highest price listed.
    model_prices: dict[str, tuple[float, float]] = {
        "claude-haiku-5-5": (0.11, 0.55),
        "claude-sonnet-4-6": (3.00, 15.00),
        "deepseek.v3.2": (0.74, 2.22),
        "nova-2-lite": (0.30, 2.50),
    }

    # Hard ceilings per call. Output costs about 8x input, so the output cap is
    # the one that protects the bill. Too low, though, and the JSON is cut off half way.
    max_input_tokens: int = 16_000
    # Reading an uploaded case is the one call that needs the whole file: 40 full pages
    # at about 4,500 characters each. Runs once per upload, on the cheap model.
    max_case_tokens: int = 60_000
    max_output_tokens_reason: int = 6_000
    max_output_tokens_fast: int = 3_000

    # --- Vector store ---
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""  # Qdrant Cloud only; local Docker has none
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

    # RERANKING IS OFF BY DEFAULT, ON EVIDENCE (see evals/SCORECARD.md).
    #
    #   hybrid only     :   32 ms/query, recall@5 87%, MRR 0.672
    #   hybrid + rerank : 3382 ms/query, recall@5 87%, MRR 0.689
    #
    # A 100x latency increase for +0.017 MRR and no recall gain. The cause is a
    # ceiling effect: hybrid retrieval already returns the correct judgment for
    # 100% of our questions, so there is nothing left for the reranker to fix
    # and the benchmark cannot discriminate between them.
    #
    # That is a statement about THIS corpus and THIS golden set, not about
    # rerankers. On a larger or noisier corpus it would likely pay for itself.
    # The implementation stays in src/retrieval/rerank.py; flip this to re-test
    # when the corpus grows.
    use_reranker: bool = False

    # --- Agents ---
    chunks_per_side: int = 5  # the setting recall@5 was measured at
    num_arguments: int = 3
    chunks_per_attack: int = 2  # opposing counsel's own search, per argument
    max_counter_chunks: int = 8  # keeps opposing counsel's prompt under max_input_tokens

    # --- API protection ---
    # Worst case for one brief is 3 passes of 6 calls at the ceilings above: 288k
    # tokens in, 72k out, about $0.18 with Haiku writing, $1.00 with
    # Sonnet 4.6. So 20 briefs a day cannot pass $4, or $20 with Sonnet. A normal
    # brief costs a small fraction of that; each one reports its own cost.
    daily_brief_limit: int = 20
    daily_ingest_limit: int = 60
    hourly_limit_per_ip: int = 10
    max_upload_mb: int = 10
    max_pages: int = 40
    cors_origins: str = "http://localhost:3000"  # comma separated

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
