"""PDF -> text, falling back to OCR per page when there is no text layer.

The key design decision is that OCR is decided PER PAGE, not per document.
Real court filings are routinely mixed: a digitally generated petition with a
scanned annexure stapled on the end. Deciding once for the whole file means you
either OCR 40 pages that did not need it (slow) or skip the one page that did
(silently losing content). Per page costs nothing extra and is simply correct.

The heuristic itself is deliberately dumb: if a page yields fewer than
`ocr_char_threshold` characters, it is almost certainly an image. A page of real
text yields thousands. A scanned page yields nearly zero. There is no ambiguous
middle ground in practice, so a smarter detector would be wasted effort - and
the threshold is in config.py, so evidence can change it.
"""

from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from src.config import settings
from src.ingest.ocr import ocr_page


@dataclass
class ParsedPage:
    page_no: int
    text: str
    used_ocr: bool


@dataclass
class ParsedDoc:
    doc_id: str
    pages: list[ParsedPage] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text.strip())

    @property
    def ocr_page_count(self) -> int:
        return sum(1 for p in self.pages if p.used_ocr)


def parse_pdf(path: str | Path, doc_id: str | None = None) -> ParsedDoc:
    """Extract text from a PDF, OCR-ing any page that has no text layer."""
    path = Path(path)
    doc = ParsedDoc(doc_id=doc_id or path.stem)

    with pymupdf.open(path) as pdf:
        for page_no, page in enumerate(pdf, start=1):
            text = page.get_text()
            used_ocr = False

            if len(text.strip()) < settings.ocr_char_threshold:
                text = ocr_page(page)
                used_ocr = True

            doc.pages.append(ParsedPage(page_no=page_no, text=text, used_ocr=used_ocr))

    return doc


def parse_text_file(path: str | Path, doc_id: str | None = None) -> ParsedDoc:
    """Load a plain .txt judgment (how the fetched corpus arrives).

    Same return type as parse_pdf so everything downstream - chunking, indexing,
    retrieval - stays unaware of where a document came from. Normalising at the
    boundary like this is why the rest of the pipeline has no format branches in it.
    """
    path = Path(path)
    body = path.read_text(encoding="utf-8", errors="ignore")
    return ParsedDoc(
        doc_id=doc_id or path.stem,
        pages=[ParsedPage(page_no=1, text=body, used_ocr=False)],
    )
