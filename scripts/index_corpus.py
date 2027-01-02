"""Parse data/corpus -> chunk -> embed -> Qdrant, and write data/chunks.jsonl.

chunks.jsonl exists because BM25 needs the raw text of every chunk, and Qdrant
is a vector index, not a document store we want to scan linearly. Writing the
chunks once at index time keeps the two retrievers looking at exactly the same
corpus - if they drifted apart, RRF would be fusing rankings over different
document sets and the results would be quietly wrong.

Run:  python scripts/index_corpus.py [--recreate]
"""

import json
import sys
from pathlib import Path

# Running `python scripts/index_corpus.py` puts scripts/ on sys.path, not the
# repo root, so `src` is not importable. pytest.ini fixes this for tests; this
# fixes it for direct script runs.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.ingest.chunker import Chunk, chunk_document  # noqa: E402
from src.ingest.parser import parse_text_file  # noqa: E402
from src.config import settings  # noqa: E402
from src.retrieval.store import ensure_collection, index_chunks  # noqa: E402

CORPUS = Path("data/corpus")
CHUNKS_PATH = Path("data/chunks.jsonl")


def main() -> None:
    recreate = "--recreate" in sys.argv

    files = sorted(CORPUS.glob("*.txt"))
    if not files and CHUNKS_PATH.exists():
        # A deployed copy ships chunks.jsonl but not the raw judgments.
        rows = CHUNKS_PATH.read_text(encoding="utf-8").splitlines()
        chunks = [Chunk(**json.loads(row)) for row in rows if row.strip()]
        ensure_collection(recreate=recreate)
        print(f"indexed {index_chunks(chunks)} chunks from {CHUNKS_PATH}")
        return
    if not files:
        raise SystemExit(f"No documents in {CORPUS} - run scripts/fetch_corpus.py first")

    all_chunks = []
    for path in files:
        doc = parse_text_file(path)
        all_chunks.extend(chunk_document(doc.text, source=doc.doc_id))

    print(f"{len(files)} documents -> {len(all_chunks)} chunks")
    print(f"  avg chunk: {sum(len(c.text) for c in all_chunks) // len(all_chunks)} chars")

    CHUNKS_PATH.write_text(
        "\n".join(
            json.dumps({"chunk_id": c.chunk_id, "text": c.text, "source": c.source})
            for c in all_chunks
        ),
        encoding="utf-8",
    )
    print(f"  wrote {CHUNKS_PATH}")

    ensure_collection(recreate=recreate)
    print("  embedding and upserting (first run downloads the model)...")
    print(f"  indexed {index_chunks(all_chunks)} chunks into '{settings.collection_name}'")


if __name__ == "__main__":
    main()
