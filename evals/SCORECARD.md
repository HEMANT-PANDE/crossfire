# Retrieval Scorecard

Corpus: 60 Supreme Court judgments, 800-token chunks (120 overlap). Golden set: 15 questions, one per document.

| Strategy | Recall@5 (chunk) | Recall@5 (doc) | MRR | Latency |
|---|---|---|---|---|
| Dense only | 67% | 93% | 0.458 | 25 ms |
| Hybrid (RRF) | 87% | 100% | 0.672 | 32 ms |
| Hybrid + rerank | 87% | 100% | 0.689 | 3396 ms |

## Remaining misses (2/15) after hybrid + rerank

- **Q7** (030_2025_4_2451_2460_EN:1): What grounds does a court rely on to quash a chargesheet under Section 482 CrPC in a case alleging abetment to suicide under Section 306 IPC?
- **Q15** (059_2025_4_521_528_EN:1): Can a suit for partition be dismissed under Order 7 Rule 11 CPC if there are triable issues?

## Caveats

- Questions were LLM-generated from known chunks. The prompt forbids reusing
  distinctive phrasing, but some lexical overlap with the source almost certainly
  survives, which flatters BM25 and therefore the hybrid rows. A hand-written set
  is the honest upgrade.
- Chunk-level recall is strict: overlapping chunks mean a neighbouring chunk often
  answers the question just as well and still scores as a miss. Document-level
  recall is the more forgiving read of the same runs.
- 15 questions is enough to see a large effect and far too few to trust a small one.
- Latency is measured after a warm-up call, single process, local Qdrant.

## Decision

Reranking is **disabled by default** (`settings.use_reranker = False`).
It bought no recall and +0.017 MRR for roughly 100x the latency. Hybrid retrieval
already returns the correct judgment for every question in this set, so the benchmark
is at its ceiling and cannot distinguish the two. That is a finding about this corpus,
not about rerankers - the implementation stays, ready to re-test when the corpus grows.
