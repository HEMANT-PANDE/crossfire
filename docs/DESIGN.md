# Crossfire — Design

> An AI second chair that argues against you before the other side does.

---

## 1. The problem

Preparing for a hearing has two expensive halves. The first is research: finding the precedent
that supports your position. The second — the one that actually loses cases — is anticipating the
precedent that *destroys* it.

Most AI legal tools solve only the first half. They retrieve supportive material, synthesise it
confidently, and hand back something that reads well and may be partly invented. A lawyer then has
to verify every citation by hand, which erases most of the time saved, and still walks into court
without having stress-tested the argument.

Crossfire does both halves, and refuses to bluff about either.

## 2. What it does

Upload a case document — including a scanned one — and Crossfire returns a prep brief containing:

- the extracted facts and legal issues,
- arguments for your position, each tied to a specific retrieved source,
- the counter-arguments opposing counsel is likely to raise, with their own supporting precedent,
- and an explicit list of any claim the system **could not verify against a real source**.

That last item is the design centre. Every claim's citation is checked against the actual
retrieved text before the brief is emitted. Claims that fail are not quietly dropped and not
quietly kept — they are surfaced as unverified, with the reason.

**Design principle: a system that reports its own uncertainty is more useful than one that is
confidently wrong.**

## 3. Architecture

```
  PDF ──► INTAKE ──► chunks ──► Qdrant (dense) + BM25 (sparse)
         OCR fallback                    ▲
         metadata extract                │
                                         │
         ┌───────────────────────────────┘
         │
         ▼
   ┌──────────┐
   │RESEARCHER│◄────────────────┐  hybrid retrieve (RRF) + cross-encoder rerank
   └────┬─────┘                 │
        ▼                       │
   ┌─────────┐                  │  retry with refined query
   │ COUNSEL │                  │  (bounded by max_retries)
   └────┬────┘                  │
        ▼                       │
  ┌─────────────────┐           │
  │ OPPOSING COUNSEL│           │
  └──────┬──────────┘           │
         ▼                      │
   ┌──────────┐  fail           │
   │ VERIFIER ├─────────────────┘
   └────┬─────┘
        │ pass
        ▼
   BRIEF (JSON) ──► Next.js UI
```

The Verifier → Researcher edge is the reason this is a graph and not a pipeline. When verification
fails, the system does not give up and does not fabricate; it reformulates the query and searches
again, bounded by a retry limit. A DAG cannot express that.

## 4. Graph state

```python
class Chunk(TypedDict):
    chunk_id: str
    text: str
    source: str        # judgment filename / citation
    score: float

class Argument(TypedDict):
    arg_id: str
    claim: str
    reasoning: str
    citations: list[str]     # chunk_ids

class Verdict(TypedDict):
    arg_id: str
    grounded: bool
    reason: str

class BriefState(TypedDict):
    case_id: str
    case_facts: str
    issues: list[str]
    query: str                    # current retrieval query, refined on retry
    retrieved: list[Chunk]
    arguments: list[Argument]
    rebuttals: list[Argument]
    verdicts: list[Verdict]
    unresolved: list[str]         # claims that failed grounding after max retries
    retry_count: int
    max_retries: int              # hard stop, default 2
```

**Rule:** state holds what more than one node needs, or what must survive a retry. Everything else
stays local to the node.

## 5. Components

### `src/ingest/`
- `parser.py` — PyMuPDF text extraction.
- `ocr.py` — if extracted characters per page fall below a threshold, the page is treated as a
  scan: rendered to an image and run through Tesseract.
- `chunker.py` — token-aware chunking with overlap. Starting point 800 tokens / 120 overlap,
  validated against recall@5 rather than assumed.
- `extractor.py` — structured metadata (parties, court, date, cited sections) via LLM structured
  output against a Pydantic schema.

### `src/retrieval/`
- `store.py` — Qdrant collection management, upsert, dense search.
- `hybrid.py` — BM25 sparse + dense, fused with Reciprocal Rank Fusion.
- `rerank.py` — cross-encoder rerank of fused top-k down to top-n.

Legal text is dense with exact tokens — section numbers, case names, statute references — that
embeddings blur together. Hybrid retrieval exists to catch what dense search misses, and the
scorecard measures the difference rather than claiming it.

### `src/agents/`
- `state.py` — the TypedDict above.
- `nodes.py` — researcher, counsel, opposing_counsel, verifier.
- `graph.py` — StateGraph assembly, conditional edge, compile.
- `prompts/` — prompts as versioned files, not inline strings.

### `src/verifier/grounding.py`
For each argument, every cited `chunk_id` must exist in the retrieved set **and** pass an
entailment check against the claim. If the grounding rate falls below threshold and retries remain,
the query is refined and control returns to the Researcher. Otherwise the brief is emitted with
failures listed in `unresolved`.

Degrading gracefully is a requirement: exhausting retries produces a brief with honest gaps, never
a crash and never a silent fabrication.

### `src/llm/router.py`
One interface over multiple providers, chosen per node by task weight, with an on-disk response
cache keyed by prompt hash. Heavy reasoning and cheap extraction do not need the same model, and
caching keeps repeated evaluation runs from re-billing identical calls.

### `src/api/`
- `POST /ingest` — accepts a PDF, returns a `job_id` immediately, processes in the background.
- `GET /jobs/{job_id}` — status polling.
- `POST /brief` — runs the graph.
- `GET /health`.

### `web/` (Next.js + Tailwind)
- Upload with live ingestion progress.
- Brief viewer: arguments and rebuttals side by side.
- **Clickable citations** — every citation opens the exact source span it was verified against.
- Unverified claims visually distinct, never hidden.

The citation drill-down is the interface expression of the whole thesis. The user can check the
system's work in one click.

## 6. Evaluation

A hand-written golden set of ~30 questions over the corpus, each with a known correct source.

| Metric | Measures | Method |
|---|---|---|
| **Recall@5** | retrieval quality | Is the known-correct chunk in the top 5? No LLM involved. |
| **Grounding rate** | hallucination | % of claims whose citation resolves to a real retrieved span. |
| **Faithfulness** | reasoning quality | LLM-as-judge: does the claim follow from the cited span? |

Run via `pytest`, emitting `evals/SCORECARD.md`, measured at three stages: dense-only baseline,
after hybrid + rerank, and after the verifier loop. Published in the README.

An AI system without measurements is a demo. The scorecard is what makes this one an engineering
project.

## 7. Technical decisions

| Choice | Rationale | Rejected |
|---|---|---|
| LangGraph | the verifier loop is a cycle | LCEL chains are DAGs |
| Qdrant | free, self-hostable, dense + sparse in one service | Pinecone (paid), Chroma (less representative of production) |
| fastembed (ONNX) | strong CPU embeddings without a ~2GB PyTorch dependency | sentence-transformers |
| Multi-provider router | cost/latency fit per node; no single rate-limit wall | one provider everywhere |
| BM25 + dense via RRF | exact legal tokens defeat pure semantic search | dense only |
| FastAPI BackgroundTasks | sufficient for current scale; ceiling documented in code | Celery + Redis |
| Next.js + Tailwind | citation drill-down needs real interactivity | Streamlit |

### Known limits (documented, not hidden)
- Job state is an in-memory dict: lost on restart, single-process only. Upgrade path is Redis or
  a jobs table.
- The corpus is a curated subset, not exhaustive case law.
- LLM-as-judge faithfulness scoring inherits the judge model's own biases.
- No fine-tuning: with a corpus this size, retrieval quality dominates generation quality, so
  effort went to hybrid search and verification instead.

## 8. Deployment

- Backend: containerised FastAPI.
- Vector store: managed Qdrant.
- Frontend: Vercel.
- **Public demo protection:** per-IP rate limiting, a capped daily request budget, and a demo mode
  backed by pre-ingested documents, so a public endpoint cannot exhaust provider quota.
