"""Download a small corpus of Indian Supreme Court judgments into data/corpus/.

HISTORY, because the rewrite is the lesson:

The first version used `datasets.load_dataset(streaming=True)` against
Sarthak213/parailegal-sc-judgments. It hung with no output and wrote nothing.
The cause was not the network: ONE ROW of that dataset is 34 MB, because it
packs a full-text index into every record. "Streaming" still had to pull tens
of megabytes before yielding a single document.

Diagnosing that took one HTTP call to HuggingFace's rows API - which turned out
to be the thing we should have used in the first place. So this version:

  - drops the `datasets` dependency entirely and uses urllib from the stdlib
  - inspects row size before trusting a dataset
  - picks therajasekhar/sc-judgments-indic-v1 (config "en"), whose `text_en`
    field is the actual judgment body

Two filters worth noting. The dataset ships a `garbled` flag marking records
whose OCR failed - free quality control, so we honour it. And we start at a
high offset because the corpus is ordered by year: 1950s judgments are scanned
and mangled, while recent ones are clean digital text with explicit "Issue for
Consideration" sections, which is exactly the structure our agents reason over.

Run:  python scripts/fetch_corpus.py
"""

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path("data/corpus")

DATASET = "therajasekhar/sc-judgments-indic-v1"
CONFIG = "en"
TEXT_FIELD = "text_en"

TARGET_DOCS = 60
START_OFFSET = 30_000  # skip the old, OCR-garbled end of the corpus
PAGE = 100             # rows API caps a page at 100
MIN_CHARS = 3_000      # skip procedural one-pagers with no reasoning
MAX_CHARS = 60_000     # skip outliers that would dominate the index

ROWS_URL = "https://datasets-server.huggingface.co/rows"


def fetch_page(offset: int, length: int) -> list[dict]:
    query = urllib.parse.urlencode(
        {"dataset": DATASET, "config": CONFIG, "split": "train",
         "offset": offset, "length": length}
    )
    with urllib.request.urlopen(f"{ROWS_URL}?{query}", timeout=60) as resp:
        payload = json.load(resp)
    return [r["row"] for r in payload.get("rows", [])]


def usable(row: dict) -> bool:
    """Keep only clean judgments of a sensible length."""
    if row.get("garbled"):
        return False
    return MIN_CHARS <= len(row.get(TEXT_FIELD) or "") <= MAX_CHARS


def slugify(value: str, fallback: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", value)[:60].strip("_") or fallback


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    written, offset = 0, START_OFFSET

    while written < TARGET_DOCS:
        rows = fetch_page(offset, PAGE)
        if not rows:
            break
        print(f"  offset {offset}: {len(rows)} rows fetched")

        for row in rows:
            if written >= TARGET_DOCS:
                break
            if not usable(row):
                continue
            name = slugify(row.get("case_id") or "", f"judgment_{offset}_{written}")
            (OUT / f"{written:03d}_{name}.txt").write_text(
                row[TEXT_FIELD], encoding="utf-8"
            )
            written += 1

        offset += PAGE

    if written == 0:
        raise SystemExit("No usable documents. Tell me - do not improvise a scraper.")
    print(f"\nWrote {written} judgments to {OUT.resolve()}")


if __name__ == "__main__":
    main()
