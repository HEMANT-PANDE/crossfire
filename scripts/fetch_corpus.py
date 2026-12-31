"""Pull a small corpus of Indian Supreme Court judgments into data/corpus/.

Two decisions worth understanding here:

1. STREAMING. These datasets run to millions of documents. `streaming=True`
   pulls records lazily over HTTP instead of downloading the whole archive, so
   we take 60 and stop. Downloading 12M judgments to use 60 would be absurd.

2. SCHEMA DISCOVERY AT RUNTIME. Every one of these datasets names its text
   column differently (`text`, `judgment`, `content`, `case_text`...), and the
   HF dataset viewer is currently erroring on some of them. Rather than hardcode
   a guess that breaks, we grab the first record, find the longest string field,
   and treat that as the judgment body. Defensive, and it costs five lines.

Run:  python scripts/fetch_corpus.py
"""

import re
from pathlib import Path

from datasets import load_dataset

OUT = Path("data/corpus")
TARGET_DOCS = 60
MIN_CHARS = 2000  # skip stubs and procedural one-pagers; we want real reasoning

# Tried in order. First one that yields usable text wins.
CANDIDATES = [
    "Sarthak213/parailegal-sc-judgments",
    "KanoonGPT/indian-case-laws",
    "therajasekhar/sc-judgments-indic-v1",
]


def longest_text_field(record: dict) -> str | None:
    """Return the key holding the most text. That is the judgment body."""
    text_fields = {k: v for k, v in record.items() if isinstance(v, str)}
    if not text_fields:
        return None
    return max(text_fields, key=lambda k: len(text_fields[k]))


def slugify(value: str, fallback: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value)[:60].strip("_")
    return slug or fallback


def try_dataset(name: str) -> int:
    print(f"\n--> trying {name}")
    ds = load_dataset(name, split="train", streaming=True)
    it = iter(ds)

    first = next(it)
    field = longest_text_field(first)
    if field is None:
        print("    no string fields; skipping")
        return 0
    print(f"    columns: {list(first.keys())}")
    print(f"    using text column: {field!r}")

    written = 0
    for i, rec in enumerate([first, *it]):
        if written >= TARGET_DOCS:
            break
        body = rec.get(field) or ""
        if len(body) < MIN_CHARS:
            continue
        # Prefer a human-readable filename if the record offers a title-ish field.
        title = next(
            (rec[k] for k in ("title", "case_name", "name", "case_title")
             if isinstance(rec.get(k), str) and rec[k]),
            "",
        )
        fname = f"{written:03d}_{slugify(title, f'judgment_{i}')}.txt"
        (OUT / fname).write_text(body, encoding="utf-8")
        written += 1

    print(f"    wrote {written} documents")
    return written


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in CANDIDATES:
        try:
            if try_dataset(name) >= 10:
                print(f"\nCorpus ready in {OUT.resolve()}")
                return
        except Exception as e:
            print(f"    failed: {type(e).__name__}: {e}")
    raise SystemExit(
        "\nAll candidate datasets failed. Tell me the errors - do not improvise a scraper."
    )


if __name__ == "__main__":
    main()
