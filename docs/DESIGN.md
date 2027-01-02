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

![System architecture](architecture.png)

Editable source: `architecture.drawio`.

The Verifier → Researcher edge is the reason this is a graph and not a pipeline. When verification
fails, the system does not give up and does not fabricate; it reformulates the query and searches
again, bounded by a retry limit. A DAG cannot express that.

## 4. Graph state

Defined in `src/agents/state.py`.

**Rule:** state holds what more than one node needs, or what must survive a retry. Everything else
stays local to the node.

Two keys have reducers:
- `retrieved` merges instead of overwriting. A claim verified in pass 1 still cites a pass-1
  chunk, so that chunk must still be there after pass 2 searches again.
- `trace` appends. It drives the live progress in the UI and the numbers in the evals.

A retry keeps every claim that passed and redoes only the ones that failed.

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
- `state.py`: shared state and reducers.
- `schemas.py`: what each LLM call must return. Models cite short labels such as `S2`, never real ids.
- `nodes.py`: researcher, counsel, opposing counsel, verifier, finalize, and the routing decision.
- `graph.py`: wiring, and the public `run_brief()`.
- `prompts/`: prompts as files, so a wording change is its own diff.

The Researcher writes two queries, one for each side. With a single query, opposing counsel would
argue from sources chosen to help us.

### `src/verifier/grounding.py`
Four checks, cheapest first:
1. Was the cited source actually retrieved?
2. Do the quoted words appear in it? (Plain code, ignoring spacing and punctuation.)
3. Does the passage support the claim? (An LLM that sees only the claim and the passage.)
4. Does a rebuttal really oppose the argument it answers? (An LLM.) Added after early runs scored
   100% while opposing counsel only repeated our own arguments.

One bad citation fails the whole claim. If fewer than 80% of claims pass and retries remain,
control returns to the Researcher. Otherwise the brief is emitted with failures in `unresolved`.
Check 2 also yields the exact span the UI highlights.

### `src/llm/router.py`
One function, `ask()`, used by every agent. Claude writes, Nova searches and checks. One provider
at a time, chosen in `.env`, with an on-disk cache and hard token limits in both directions.

### `src/api/`
- `POST /ingest`: accepts a PDF, returns a `job_id`.
- `POST /brief`: starts the agents, returns a `job_id`.
- `GET /jobs/{job_id}`: status, live agent events, and the result.
- `GET /demo`, `GET /demo/{id}`: saved sample briefs.
- `GET /health`.

An uploaded case is **never** added to the judgment library. Otherwise the agents could cite the
user's own filing as precedent. The PDF is saved to a private S3
bucket under a random name when `S3_BUCKET` is set, and no copy stays on the server.

### `web/` (Next.js + Tailwind)
- Upload with live ingestion progress.
- Brief viewer: arguments and rebuttals side by side.
- **Clickable citations** — every citation opens the exact source span it was verified against.
- Unverified claims visually distinct, never hidden.

The citation drill-down is the interface expression of the whole thesis. The user can check the
system's work in one click.

## 6. Evaluation

| Metric | Measures | Method |
|---|---|---|
| **Recall@5** | retrieval | Is the known-correct chunk in the top 5? 15 questions, no LLM. |
| **Verifier catch rate and false alarms** | can the checker be fooled? | Hand-labelled true, overreaching, reversed and off-topic claims. |
| **Grounding rate** | hallucination | Share of claims that pass every check, before and after the retry loop. |

Results: `evals/SCORECARD.md` (retrieval) and `evals/AGENT_SCORECARD.md` (agents).

An AI system without measurements is a demo. The scorecard is what makes this one an engineering
project.

## 7. Technical decisions

| Choice | Rationale | Rejected |
|---|---|---|
| LangGraph | the verifier loop is a cycle | LCEL chains are DAGs |
| Qdrant | free, self-hostable, dense + sparse in one service | Pinecone (paid), Chroma (less representative of production) |
| fastembed (ONNX) | strong CPU embeddings without a ~2GB PyTorch dependency | sentence-transformers |
| Claude Haiku 5.5 to write, Amazon Nova 2 Lite to search and check, both on Bedrock | the checker is not the model that wrote the claims; no free-tier token ceiling | one model for both jobs; Nova Sonic (voice only, no Converse API); free tiers, where 8,000 tokens a minute cannot carry a multi-agent run |
| BM25 + dense via RRF | exact legal tokens defeat pure semantic search | dense only |
| FastAPI BackgroundTasks | sufficient for current scale; ceiling documented in code | Celery + Redis |
| Next.js + Tailwind | citation drill-down needs real interactivity | Streamlit |

### Known limits (documented, not hidden)
- Job state is an in-memory dict: lost on restart, single-process only. Upgrade path is Redis or
  a jobs table.
- The corpus is a curated subset, not exhaustive case law.
- The verifier's last two checks are a model's opinion.
- "Verified" means the passage supports the claim, not that the argument is good.
- Case text is sent to the LLM provider, and to LangSmith when tracing is on.
- No fine-tuning: with a corpus this size, retrieval quality dominates generation quality, so
  effort went to hybrid search and verification instead.

## 8. Deployment

- Backend: containerised FastAPI.
- Vector store: managed Qdrant.
- Frontend: Vercel.
- **Public demo protection:** per-IP rate limiting, a capped daily request budget, and a demo mode
  backed by pre-ingested documents, so a public endpoint cannot exhaust provider quota.
