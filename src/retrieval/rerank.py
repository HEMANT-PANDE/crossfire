"""Cross-encoder reranking of retrieved candidates.

WHAT A RERANKER DOES THAT RETRIEVAL CANNOT. Embedding search is a bi-encoder:
the query and the document are encoded SEPARATELY, into fixed vectors, and
compared. The document's vector was computed long before your question existed,
so it cannot possibly be tailored to it. That independence is what makes the
search fast - every document vector is precomputed and indexed.

A cross-encoder puts the query and the document through the model TOGETHER and
scores the pair directly, so the model can attend to how this specific question
relates to this specific passage. Much more accurate, and far too slow to run
over a whole corpus, because nothing can be precomputed.

Hence the standard two-stage design, and the answer to "why not just rerank
everything?": cheap retrieval casts a wide, imprecise net (40 candidates), then
the expensive model sorts only those. Reranking 40 chunks is milliseconds;
reranking 600 would be seconds, and reranking a real corpus would be minutes.
"""

from functools import lru_cache

from fastembed.rerank.cross_encoder import TextCrossEncoder

from src.config import settings
from src.retrieval.store import Hit

RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"


@lru_cache(maxsize=1)
def _reranker() -> TextCrossEncoder:
    return TextCrossEncoder(model_name=RERANK_MODEL)


def rerank(query: str, hits: list[Hit], top_n: int | None = None) -> list[Hit]:
    """Re-score candidates against the query and return the best `top_n`."""
    if not hits:
        return []

    scores = list(_reranker().rerank(query, [h.text for h in hits]))

    rescored = [
        Hit(chunk_id=h.chunk_id, text=h.text, source=h.source, score=float(s))
        for h, s in zip(hits, scores)
    ]
    rescored.sort(key=lambda h: h.score, reverse=True)
    return rescored[: top_n or settings.top_n_rerank]
