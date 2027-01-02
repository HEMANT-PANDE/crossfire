"""Build a golden evaluation set: questions with a known correct source chunk.

HOW A GOLDEN SET WORKS. To measure retrieval you need questions whose right
answer you already know. We invert the problem: pick a chunk first, then ask a
model to write a question that chunk answers. The chunk's id is the ground
truth by construction.

THE BIAS THIS INTRODUCES, STATED UP FRONT. A model shown a passage tends to
write a question reusing that passage's vocabulary. Lexical overlap is exactly
what BM25 rewards, so a naively generated set FLATTERS keyword search and makes
hybrid retrieval look better than it is. An eval you have accidentally rigged
is worse than no eval, because you will trust it.

Two mitigations here:
  1. The prompt forbids reusing distinctive phrasing and asks for the question
     a lawyer would actually type - natural language, not an extract.
  2. One chunk per document, so no single judgment dominates the score.

It does not eliminate the bias. The scorecard says so, and a hand-written set
remains the honest upgrade. Knowing the limits of your own measurement is the
difference between evaluation and self-congratulation.

Run:  python evals/build_golden_set.py
"""

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.llm.router import invoke_text  # noqa: E402
from src.llm.router import get_llm  # noqa: E402

CHUNKS = Path("data/chunks.jsonl")
OUT = Path("evals/golden_set.json")

N_QUESTIONS = 15
MIN_CHARS = 2000
# Only send this much of a chunk to the model. Groq's free tier caps tokens
# per MINUTE (8000), and full 3000-char chunks sent in a loop blow through it.
# The opening of a passage is enough to frame a question about it.
SEND_CHARS = 2500
SEED = 7  # fixed so the set is reproducible, not a different one every run

PROMPT = """You are building a test set for a legal research system.

Below is an extract from an Indian Supreme Court judgment. Write ONE question
that a practising lawyer might realistically type into a legal research tool,
which this extract answers.

Rules:
- Ask about the legal substance: the issue, the holding, the reasoning, the test applied.
- Do NOT copy distinctive phrases or sentences from the extract. Rephrase in
  ordinary professional language.
- Do NOT mention the case name, the parties, or the judges.
- Do NOT write a question that only makes sense if you have already read this
  passage (nothing like "what did the court say in paragraph 3").
- One sentence. It must be answerable from this extract.

EXTRACT:
{text}
"""


# No structured output here, deliberately. The first version used a Pydantic
# schema and Groq's 20B model failed with "Tool choice is required, but model
# did not call a tool" - it wrote a perfectly good question and simply did not
# wrap it in a tool call. Small models are unreliable at forced tool calling.
#
# But the real error was reaching for a schema at all. Structured output earns
# its keep when you need several typed fields (see src/ingest/extractor.py).
# For ONE string it buys nothing and adds a failure mode. Plain text, stripped.


def pick_chunks(chunks: list[dict], n: int) -> list[dict]:
    """One substantial chunk per document, so no judgment dominates the score."""
    by_source: dict[str, list[dict]] = {}
    for c in chunks:
        if len(c["text"]) >= MIN_CHARS:
            by_source.setdefault(c["source"], []).append(c)

    rng = random.Random(SEED)
    sources = sorted(by_source)
    rng.shuffle(sources)

    picked = []
    for source in sources[:n]:
        candidates = by_source[source]
        # Skip the first chunk of a judgment: it is the caption and headnote,
        # which is metadata rather than reasoning.
        body = candidates[1:] or candidates
        picked.append(rng.choice(body))
    return picked


def clean(text: str) -> str:
    """Normalise model output into one plain line.

    Models emit typographic Unicode - narrow no-break spaces, curly quotes,
    en dashes. Harmless in the JSON, but it crashed this script's own progress
    print on a cp1252 Windows console. Normalising at the boundary is cheaper
    than making every consumer defensive.
    """
    for bad, good in ((" ", " "), (" ", " "), ("’", "'"),
                      ("‘", "'"), ("“", '"'), ("”", '"'),
                      ("–", "-"), ("—", "-")):
        text = text.replace(bad, good)
    return " ".join(text.split())


def ask(llm, chunk: dict, attempts: int = 2) -> str:
    """Generate one question, retrying if the model returns nothing.

    An empty question is worse than a missing one: it would sit in the golden
    set as an un-answerable test case and silently drag every score down, and
    you would spend an hour blaming retrieval.
    """
    for _ in range(attempts):
        question = clean(invoke_text(llm, PROMPT.format(text=chunk["text"][:SEND_CHARS])))
        if len(question) > 15:
            return question
    return ""


def main() -> None:
    # The console is cp1252; the data is UTF-8. Without this, printing a curly
    # quote kills the run after the API calls have already been paid for.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    chunks = [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines() if line.strip()]
    selected = pick_chunks(chunks, N_QUESTIONS)
    print(f"{len(chunks)} chunks -> {len(selected)} selected, one per document")

    llm = get_llm(tier="fast")
    entries, skipped = [], 0

    for chunk in selected:
        question = ask(llm, chunk)
        if not question:
            skipped += 1
            print(f"  -- SKIPPED {chunk['chunk_id']} (model returned nothing twice)")
            continue
        entries.append({
            "id": len(entries) + 1,
            "question": question,
            "gold_chunk_id": chunk["chunk_id"],
            "gold_source": chunk["source"],
        })
        print(f"  {len(entries):2}. {question[:88]}")

    OUT.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {len(entries)} questions to {OUT}" + (f" ({skipped} skipped)" if skipped else ""))
    print("REVIEW THEM BY HAND. A generated question you have not read is not ground truth.")


if __name__ == "__main__":
    main()
