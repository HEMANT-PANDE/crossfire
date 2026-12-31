"""Split a judgment into retrievable chunks.

Chunking is a RETRIEVAL decision, not a formatting one. This is the part most
people get wrong, so it is worth being precise about the tradeoff:

  Too small (200 tokens): the chunk loses the context that would make it
  findable. "The appeal is allowed" is meaningless without the surrounding
  reasoning, and its embedding points nowhere useful.

  Too large (3000 tokens): the embedding is an average of everything in the
  chunk. A judgment covering limitation, jurisdiction and costs produces one
  vector that is mediocre at matching all three - the specific thing you
  searched for gets diluted by everything else in the box.

800 tokens is a starting hypothesis. Day 2 measures it against recall@5 and we
change it if the data says so.

WHY OVERLAP: without it, a holding that straddles a boundary is destroyed -
the setup lands in chunk 7, the conclusion in chunk 8, and neither chunk can
answer the question on its own. Overlap means every sentence appears in a chunk
that also contains what came before it.

ON TOKEN COUNTING: we approximate 4 characters per token instead of running a
real tokenizer. Gemini and Llama tokenize differently anyway, so there is no
single "correct" count to chase, and for sizing the error is immaterial. What
matters is that the rule is CONSISTENT, so the recall@5 comparison between
settings is honest. If you want the real number later, add tiktoken - but
measure first and find out whether it moves the metric at all.
"""

import re
from dataclasses import dataclass

from src.config import settings

CHARS_PER_TOKEN = 4


@dataclass
class Chunk:
    chunk_id: str  # "doc_id:index" - stable, human-readable, and what the
    text: str      # verifier later uses to prove a citation is real
    source: str


def _split_oversized(paragraph: str, budget: int) -> list[str]:
    """Break a single paragraph that is already larger than one chunk.

    Prefer a sentence boundary so we do not cut mid-sentence; fall back to a
    hard cut if the paragraph is one enormous run-on (legal writing does this).
    """
    pieces = []
    while len(paragraph) > budget:
        window = paragraph[:budget]
        cut = max(window.rfind(". "), window.rfind("; "))
        if cut < budget // 2:  # no sensible boundary - take the hard cut
            cut = budget
        else:
            cut += 1
        pieces.append(paragraph[:cut].strip())
        paragraph = paragraph[cut:].lstrip()
    if paragraph:
        pieces.append(paragraph)
    return pieces


def _tail(text: str, overlap: int) -> str:
    """Last `overlap` characters, starting at a sentence boundary where possible."""
    if overlap <= 0 or not text:
        return ""
    tail = text[-overlap:]
    cut = tail.find(". ")
    return tail[cut + 2:] if 0 <= cut < overlap // 2 else tail


def chunk_document(
    text: str,
    source: str,
    max_tokens: int | None = None,
    overlap_tokens: int | None = None,
) -> list[Chunk]:
    """Pack paragraphs into overlapping chunks of roughly `max_tokens`."""
    budget = (max_tokens or settings.chunk_tokens) * CHARS_PER_TOKEN
    overlap = (overlap_tokens or settings.chunk_overlap) * CHARS_PER_TOKEN

    # Paragraphs are the natural seam in a judgment - respect them where we can.
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]

    chunks: list[str] = []
    buffer = ""

    for para in paragraphs:
        for piece in (_split_oversized(para, budget) if len(para) > budget else [para]):
            if buffer and len(buffer) + len(piece) + 2 > budget:
                chunks.append(buffer)
                buffer = (_tail(buffer, overlap) + "\n\n" + piece).strip()
            else:
                buffer = f"{buffer}\n\n{piece}" if buffer else piece

    if buffer.strip():
        chunks.append(buffer)

    return [
        Chunk(chunk_id=f"{source}:{i}", text=c.strip(), source=source)
        for i, c in enumerate(chunks)
    ]
