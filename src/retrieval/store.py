"""Dense vector storage and search, backed by Qdrant.

WHY COSINE DISTANCE: bge models are trained with a cosine objective, so cosine
is the metric their vector space was actually built for. Using euclidean here
would not crash - it would just quietly retrieve slightly worse results, which
is the most expensive kind of mistake because nothing tells you it happened.

WHY `query_embed` AND `embed` ARE DIFFERENT CALLS: bge is an asymmetric model.
It expects a short question and a long passage to be encoded differently, and
fastembed applies the required query instruction prefix for you in
`query_embed`. Encoding a question with the document method is a silent
quality loss - everything runs, recall is just worse than it should be. This is
exactly the sort of thing the eval harness exists to catch.
"""

from dataclasses import dataclass
from functools import lru_cache

from fastembed import TextEmbedding
from qdrant_client import QdrantClient, models

from src.config import settings
from src.ingest.chunker import Chunk

BATCH = 128


@dataclass
class Hit:
    """One retrieved chunk. The shape the whole retrieval layer speaks in."""
    chunk_id: str
    text: str
    source: str
    score: float


# Both are expensive to construct (the embedder loads an ONNX model), and both
# are stateless once built - so build each exactly once per process.
@lru_cache(maxsize=1)
def _embedder() -> TextEmbedding:
    return TextEmbedding(settings.embed_model)


@lru_cache(maxsize=1)
def _client() -> QdrantClient:
    # The cloud is further away than localhost, so allow more than the default 5 seconds.
    return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None, timeout=30)


def embed_documents(texts: list[str]) -> list[list[float]]:
    return [list(v) for v in _embedder().embed(texts)]


def embed_query(text: str) -> list[float]:
    return list(next(iter(_embedder().query_embed(text))))


def ensure_collection(recreate: bool = False) -> None:
    client = _client()
    exists = client.collection_exists(settings.collection_name)

    if exists and recreate:
        client.delete_collection(settings.collection_name)
        exists = False

    if not exists:
        client.create_collection(
            collection_name=settings.collection_name,
            vectors_config=models.VectorParams(
                size=settings.embed_dim,
                distance=models.Distance.COSINE,
            ),
        )


def index_chunks(chunks: list[Chunk]) -> int:
    """Embed and upsert chunks. Returns how many were written."""
    client = _client()

    for start in range(0, len(chunks), BATCH):
        batch = chunks[start:start + BATCH]
        vectors = embed_documents([c.text for c in batch])
        client.upsert(
            collection_name=settings.collection_name,
            points=[
                models.PointStruct(
                    # Qdrant point ids must be int or UUID, but our chunk_id is
                    # a readable string ("judgment_7:3"), so it lives in the
                    # payload and the position supplies the numeric id.
                    id=start + offset,
                    vector=vector,
                    payload={"chunk_id": c.chunk_id, "text": c.text, "source": c.source},
                )
                for offset, (c, vector) in enumerate(zip(batch, vectors))
            ],
        )

    return len(chunks)


def dense_search(query: str, limit: int | None = None) -> list[Hit]:
    result = _client().query_points(
        collection_name=settings.collection_name,
        query=embed_query(query),
        limit=limit or settings.top_k_dense,
        with_payload=True,
    )
    return [
        Hit(
            chunk_id=p.payload["chunk_id"],
            text=p.payload["text"],
            source=p.payload["source"],
            score=p.score,
        )
        for p in result.points
    ]
