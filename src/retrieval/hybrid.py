"""Hybrid retrieval: dense vectors + BM25 keyword search, fused with RRF.

THE PROBLEM DENSE SEARCH HAS. Embeddings encode meaning, and meaning is exactly
the wrong tool for "Section 138". To an embedding model, "Section 138" and
"Section 142" are nearly identical vectors - both are "a statutory provision of
the Negotiable Instruments Act" - because semantically they ARE nearly
identical. But to a lawyer they are completely different questions. Legal text
is full of these: section numbers, case names, dates, docket numbers. BM25 does
not care about meaning at all; it matches the literal token. The two methods
fail in opposite directions, which is precisely why combining them works.

WHY RECIPROCAL RANK FUSION, AND WHY RANKS INSTEAD OF SCORES. BM25 returns
unbounded positive scores (3.8, 12.1, 0.4); cosine similarity returns roughly
0-1. Adding or averaging those is meaningless - you would be summing different
units, and whichever scale happens to be larger silently wins. RRF throws the
scores away and keeps only the ORDERING:

    score(doc) = sum over retrievers of  1 / (K + rank_in_that_retriever)

A document ranked #1 by both retrievers beats one ranked #1 by a single
retriever. K=60 is the value from the original RRF paper; it damps the gap
between rank 1 and rank 2 so a single confident retriever cannot dominate.

KNOWN CEILING: the BM25 index is rebuilt in memory from chunks.jsonl at
startup. At 60 judgments that costs well under a second. It does not persist
and it is per-process, so it would not survive multiple API workers.
# ponytail: in-memory BM25, move sparse vectors into Qdrant if the corpus or
# the worker count grows.
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Okapi

from src.config import settings
from src.retrieval.store import Hit, dense_search

CHUNKS_PATH = Path("data/chunks.jsonl")
RRF_K = 60


@dataclass
class _Corpus:
    bm25: BM25Okapi
    chunks: list[dict]


def tokenize(text: str) -> list[str]:
    """Lowercased alphanumeric tokens.

    Deliberately keeps digits: "138" and "1881" are the whole point of having
    keyword search in a legal corpus. A tokenizer that strips numbers would
    throw away the signal BM25 was added to capture.
    """
    return re.findall(r"[a-z0-9]+", text.lower())


@lru_cache(maxsize=1)
def _corpus() -> _Corpus:
    if not CHUNKS_PATH.exists():
        raise FileNotFoundError(
            f"{CHUNKS_PATH} missing - run `python scripts/index_corpus.py` first"
        )
    chunks = [json.loads(line) for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    return _Corpus(bm25=BM25Okapi([tokenize(c["text"]) for c in chunks]), chunks=chunks)


def sparse_search(query: str, limit: int | None = None) -> list[Hit]:
    corpus = _corpus()
    scores = corpus.bm25.get_scores(tokenize(query))
    limit = limit or settings.top_k_sparse

    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:limit]
    return [
        Hit(
            chunk_id=corpus.chunks[i]["chunk_id"],
            text=corpus.chunks[i]["text"],
            source=corpus.chunks[i]["source"],
            score=float(scores[i]),
        )
        for i in ranked
        if scores[i] > 0
    ]


def rrf_fuse(rankings: list[list[Hit]], k: int = RRF_K) -> list[Hit]:
    """Combine several ranked lists into one by reciprocal rank fusion."""
    scores: dict[str, float] = {}
    seen: dict[str, Hit] = {}

    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (k + rank)
            seen.setdefault(hit.chunk_id, hit)

    return [
        Hit(chunk_id=cid, text=seen[cid].text, source=seen[cid].source, score=score)
        for cid, score in sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    ]


def hybrid_search(query: str, limit: int | None = None) -> list[Hit]:
    """Dense + sparse, fused. The candidate pool the reranker then refines."""
    dense = dense_search(query, settings.top_k_dense)
    sparse = sparse_search(query, settings.top_k_sparse)
    fused = rrf_fuse([dense, sparse])
    return fused[:limit] if limit else fused


def retrieve(query: str, limit: int | None = None) -> list[Hit]:
    """The one retrieval entry point the rest of the system should call.

    Everything above is a building block; this is the configured pipeline.
    Agents ask for context and get whatever the current, measured-best setup
    is - they do not each decide whether to rerank. When the scorecard changes
    the answer, it changes in config.py and here, not in five call sites.
    """
    limit = limit or settings.top_n_rerank

    if not settings.use_reranker:
        return hybrid_search(query, limit)

    from src.retrieval.rerank import rerank  # imported lazily: loading the
    return rerank(query, hybrid_search(query, 40), limit)  # model costs seconds
