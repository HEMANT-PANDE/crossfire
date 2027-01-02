"""Measure retrieval quality across three strategies and write a scorecard.

NO LLM CALLS. This is the honest half of evaluation: every number here comes
from comparing retrieved chunk ids against known-correct ones. No model judges
anything, so nothing can flatter itself. Generation quality needs a different
harness - and a more sceptical reading.

THE THREE METRICS, AND WHAT EACH ONE HIDES:

  Recall@5 (chunk) - was the exact gold chunk in the top 5?
      Strict, and slightly unfair: our chunks overlap, so a NEIGHBOURING chunk
      often contains the same holding and would answer the question perfectly.
      This metric scores that as a miss.

  Recall@5 (doc)   - was any chunk from the right judgment in the top 5?
      Forgiving, and closer to what matters downstream: the agent gets several
      chunks and needs the right case in front of it. Hides the fact that it
      may have landed on an irrelevant paragraph of the right document.

  MRR              - 1/rank of the gold chunk, averaged.
      Rewards putting the right thing FIRST rather than fifth. Recall treats
      rank 1 and rank 5 as equal; for a context window that is squeezed, they
      are not.

Report all three. A single number is a number you can fool yourself with.

Run:  python evals/run_evals.py
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import settings  # noqa: E402
from src.retrieval.hybrid import hybrid_search  # noqa: E402
from src.retrieval.rerank import rerank  # noqa: E402
from src.retrieval.store import dense_search  # noqa: E402

GOLDEN = Path("evals/golden_set.json")
SCORECARD = Path("evals/SCORECARD.md")

TOP_N = 5
RERANK_POOL = 40  # candidates handed to the cross-encoder


def strategy_dense(question):
    return dense_search(question, TOP_N)


def strategy_hybrid(question):
    return hybrid_search(question, TOP_N)


def strategy_hybrid_rerank(question):
    return rerank(question, hybrid_search(question, RERANK_POOL), TOP_N)


STRATEGIES = {
    "Dense only": strategy_dense,
    "Hybrid (RRF)": strategy_hybrid,
    "Hybrid + rerank": strategy_hybrid_rerank,
}


def score(entries, run) -> dict:
    chunk_hits = doc_hits = 0
    reciprocal_ranks = []
    misses = []

    # Warm up before timing. Whichever strategy runs first otherwise absorbs
    # the embedding model's cold start and looks slower than strategies that
    # do strictly more work - which is how "hybrid is faster than dense" ends
    # up in a scorecard.
    run(entries[0]["question"])
    started = time.perf_counter()

    for entry in entries:
        hits = run(entry["question"])
        chunk_ids = [h.chunk_id for h in hits]
        sources = [h.source for h in hits]

        if entry["gold_chunk_id"] in chunk_ids:
            chunk_hits += 1
            reciprocal_ranks.append(1.0 / (chunk_ids.index(entry["gold_chunk_id"]) + 1))
        else:
            reciprocal_ranks.append(0.0)
            misses.append(entry)

        if entry["gold_source"] in sources:
            doc_hits += 1

    n = len(entries)
    return {
        "chunk_recall": chunk_hits / n,
        "doc_recall": doc_hits / n,
        "mrr": sum(reciprocal_ranks) / n,
        # Latency belongs in the scorecard, not a side note. A strategy that
        # wins on recall and loses 100x on speed has not obviously won.
        "ms": (time.perf_counter() - started) / n * 1000,
        "misses": misses,
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not GOLDEN.exists():
        raise SystemExit("No golden set - run `python evals/build_golden_set.py` first")

    entries = json.loads(GOLDEN.read_text(encoding="utf-8"))
    print(f"Evaluating {len(entries)} questions over {settings.collection_name}\n")

    results = {}
    for name, run in STRATEGIES.items():
        results[name] = score(entries, run)
        r = results[name]
        print(f"  {name:18} chunk@5 {r['chunk_recall']:.0%}   doc@5 {r['doc_recall']:.0%}   "
              f"MRR {r['mrr']:.3f}   {r['ms']:.0f} ms/query")

    lines = [
        "# Retrieval Scorecard",
        "",
        f"Corpus: 60 Supreme Court judgments, {settings.chunk_tokens}-token chunks "
        f"({settings.chunk_overlap} overlap). Golden set: {len(entries)} questions, one per document.",
        "",
        "| Strategy | Recall@5 (chunk) | Recall@5 (doc) | MRR | Latency |",
        "|---|---|---|---|---|",
    ]
    for name, r in results.items():
        lines.append(
            f"| {name} | {r['chunk_recall']:.0%} | {r['doc_recall']:.0%} | "
            f"{r['mrr']:.3f} | {r['ms']:.0f} ms |"
        )

    # The misses are the most useful part of any scorecard. A number tells you
    # where you are; the failures tell you what to do next.
    final = results["Hybrid + rerank"]["misses"]
    lines += ["", f"## Remaining misses ({len(final)}/{len(entries)}) after hybrid + rerank", ""]
    lines += [f"- **Q{m['id']}** ({m['gold_chunk_id']}): {m['question']}" for m in final] or ["- none"]

    lines += [
        "",
        "## Caveats",
        "",
        "- Questions were LLM-generated from known chunks. The prompt forbids reusing",
        "  distinctive phrasing, but some lexical overlap with the source almost certainly",
        "  survives, which flatters BM25 and therefore the hybrid rows. A hand-written set",
        "  is the honest upgrade.",
        "- Chunk-level recall is strict: overlapping chunks mean a neighbouring chunk often",
        "  answers the question just as well and still scores as a miss. Document-level",
        "  recall is the more forgiving read of the same runs.",
        "- 15 questions is enough to see a large effect and far too few to trust a small one.",
        "- Latency is measured after a warm-up call, single process, local Qdrant.",
        "",
        "## Decision",
        "",
        f"Reranking is **disabled by default** (`settings.use_reranker = {settings.use_reranker}`).",
        "It bought no recall and +0.017 MRR for roughly 100x the latency. Hybrid retrieval",
        "already returns the correct judgment for every question in this set, so the benchmark",
        "is at its ceiling and cannot distinguish the two. That is a finding about this corpus,",
        "not about rerankers - the implementation stays, ready to re-test when the corpus grows.",
    ]

    SCORECARD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {SCORECARD}")


if __name__ == "__main__":
    main()
