"""Tests for the ingestion pipeline.

These are deliberately about BEHAVIOUR we would notice breaking, not coverage
for its own sake. Four things actually matter here:

  - a digital PDF is read without invoking OCR (otherwise we waste 300 DPI
    renders on every page of every document)
  - a scanned PDF still yields text (the OCR path is wired up and working)
  - chunks respect the size budget (an oversized chunk silently degrades
    retrieval and you will not notice until recall@5 is bad)
  - chunks overlap (the boundary-straddling-holding problem)

No LLM calls here. Tests that hit a network API are slow, flaky, and bill you
for the privilege. The extractor is exercised separately.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from src.ingest.chunker import CHARS_PER_TOKEN, chunk_document
from src.ingest.parser import parse_pdf

FIXTURES = Path("tests/fixtures")


@pytest.fixture(scope="session", autouse=True)
def fixtures():
    """Build the test PDFs once if they are not already on disk."""
    if not (FIXTURES / "scanned.pdf").exists():
        subprocess.run([sys.executable, "tests/make_fixtures.py"], check=True)


def test_digital_pdf_does_not_use_ocr():
    doc = parse_pdf(FIXTURES / "digital.pdf")
    assert doc.ocr_page_count == 0, "digital PDF should never reach the OCR path"
    assert "Section 138" in doc.text


def test_scanned_pdf_falls_back_to_ocr():
    doc = parse_pdf(FIXTURES / "scanned.pdf")
    assert doc.ocr_page_count == 1, "scanned page should have triggered OCR"
    # OCR is never character-perfect, so assert on a distinctive token rather
    # than the whole string. Asserting exact OCR output gives you a flaky test.
    assert "138" in doc.text


def test_chunks_respect_budget():
    text = "\n\n".join(f"Paragraph {i}. " + "legal reasoning " * 40 for i in range(50))
    chunks = chunk_document(text, source="doc", max_tokens=200, overlap_tokens=40)
    budget = 200 * CHARS_PER_TOKEN
    oversized = [c.chunk_id for c in chunks if len(c.text) > budget * 1.1]
    assert not oversized, f"chunks over budget: {oversized}"
    assert len(chunks) > 1


def test_chunks_overlap():
    text = "\n\n".join(f"Paragraph number {i} with distinctive content." for i in range(40))
    chunks = chunk_document(text, source="doc", max_tokens=100, overlap_tokens=30)
    assert len(chunks) >= 2
    # The tail of one chunk should reappear at the head of the next.
    shared = any(
        chunks[i].text[-40:].strip() and chunks[i].text[-40:].strip()[:20] in chunks[i + 1].text
        for i in range(len(chunks) - 1)
    )
    assert shared, "no overlap between consecutive chunks"


def test_chunk_ids_are_stable_and_unique():
    text = "\n\n".join(f"Para {i}. " + "words " * 60 for i in range(20))
    ids = [c.chunk_id for c in chunk_document(text, source="judgment_7", max_tokens=150)]
    assert len(ids) == len(set(ids))
    assert ids[0] == "judgment_7:0"  # the verifier depends on this format
