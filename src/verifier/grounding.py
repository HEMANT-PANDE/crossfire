"""Is this citation real, and does it support the claim?

FOUR CHECKS, CHEAPEST FIRST. The first two are plain code, so they cost nothing
and cannot be talked round:

  1. Was the cited source actually retrieved?      -> catches invented cases
  2. Do the quoted words appear in that source?    -> catches invented quotes
  3. Does the passage support the claim? (an LLM)  -> catches real quotes that
                                                      do not prove the point
  4. Does a rebuttal really rebut? (an LLM)        -> catches "opposing" counsel
                                                      quietly agreeing with us

Check 4 exists because early runs scored 100% verified while the rebuttals merely
repeated our own arguments. Each was true and correctly quoted. True is not enough.

Only claims that survive 1 and 2 reach the LLM. Check 2 also gives us the exact
character span, which is what the UI highlights when you click a citation.

KNOWN LIMIT: checks 3 and 4 are a model's opinion. evals/run_agent_evals.py measures how
often it is fooled, using claims we know are wrong.
"""

import re

from src.agents.prompts import load_prompt
from src.agents.schemas import JudgeOutput, OppositionOutput
from src.agents.state import Argument, Chunk, Verdict
from src.llm.router import ask

CONTEXT_CHARS = 400  # shown to the judge on each side of the quote
MIN_QUOTE_CHARS = 20  # letters and digits; shorter "quotes" match by accident


def _squash(text: str) -> tuple[str, list[int]]:
    """Lowercase letters and digits only, plus each one's position in the original.

    PDF text is full of stray line breaks, double spaces and curly quotes. Comparing
    only letters and digits ignores that noise while still requiring every WORD to
    match. The position list maps a match back to the original text.
    """
    chars, positions = [], []
    for i, ch in enumerate(text):
        if ch.isalnum():
            # One output per input char: "İ".lower() is two characters and
            # would shift every position after it.
            chars.append(ch.lower()[0])
            positions.append(i)
    return "".join(chars), positions


def locate(quote: str, text: str) -> list[int] | None:
    """[start, end] of the quote in text, or None if it is not really there.

    "..." is allowed: each part must then appear, in order.
    """
    haystack, positions = _squash(text)
    parts = [p for p in (_squash(s)[0] for s in re.split(r"\.{3,}|…", quote)) if p]
    if sum(map(len, parts)) < MIN_QUOTE_CHARS:
        return None

    start = None
    cursor = 0
    for part in parts:
        found = haystack.find(part, cursor)
        if found < 0:
            return None
        start = found if start is None else start
        cursor = found + len(part)
    return [positions[start], positions[cursor - 1] + 1]


def verify(arguments: list[Argument], chunks: list[Chunk],
           answering: dict[str, str] | None = None) -> list[Verdict]:
    """One verdict per argument. Any bad citation fails the whole argument.

    answering: the text of each argument being rebutted, by id. Needed for check 4.
    """
    by_id = {c["chunk_id"]: c for c in chunks}
    verdicts: dict[str, Verdict] = {}
    to_judge = []

    for arg in arguments:
        spans, problem = [], "" if arg["citations"] else "No source was cited."
        for cite in arg["citations"]:
            chunk = by_id.get(cite["chunk_id"])
            span = locate(cite["quote"], chunk["text"]) if chunk else None
            spans.append(span)
            if not chunk:
                problem = problem or "Cites a source that was never retrieved."
            elif not span:
                problem = problem or "The quoted words do not appear in the cited source."
        verdicts[arg["arg_id"]] = Verdict(
            arg_id=arg["arg_id"], grounded=False, reason=problem, spans=spans
        )
        if not problem:
            to_judge.append(arg)

    if to_judge:
        for arg_id, supported, reason in _judge(to_judge, verdicts, by_id):
            if arg_id in verdicts and not verdicts[arg_id]["reason"]:
                verdicts[arg_id].update(grounded=supported, reason=reason)

    rebuttals = [a for a in to_judge if a["rebuts"] and verdicts[a["arg_id"]]["grounded"]]
    if rebuttals:
        checks = opposition(rebuttals, answering or {})
        for arg in rebuttals:
            opposes, reason = checks.get(arg["arg_id"], (False, "No verdict on whether it opposes."))
            if not opposes:
                verdicts[arg["arg_id"]].update(
                    grounded=False, reason=f"Does not oppose the argument: {reason}")

    for v in verdicts.values():
        # Silence from the judge is not approval.
        v["reason"] = v["reason"] or "The checker returned no verdict for this claim."
    return [verdicts[a["arg_id"]] for a in arguments]


def _judge(arguments, verdicts, by_id):
    items = []
    for arg in arguments:
        passages = []
        for cite, (start, end) in zip(arg["citations"], verdicts[arg["arg_id"]]["spans"]):
            text = by_id[cite["chunk_id"]]["text"]
            passages.append(text[max(0, start - CONTEXT_CHARS):end + CONTEXT_CHARS])
        items.append(
            f"ITEM {arg['arg_id']}\nCLAIM: {arg['claim']}\nPASSAGE:\n" + "\n[...]\n".join(passages)
        )
    # The judge sees only claims and passages: no facts, no side, no reasoning. It
    # cannot be swayed by the argument it is checking. It is also a different model
    # from the one that wrote the claims (see src/llm/router.py).
    out = ask("fast", JudgeOutput, load_prompt("judge").format(items="\n\n".join(items)))
    return [(j.arg_id.replace("ITEM", "").strip(), j.supported, j.reason) for j in out.judgements]


def opposition(rebuttals: list[Argument], answering: dict[str, str]) -> dict[str, tuple[bool, str]]:
    """{rebuttal id: (does it oppose?, why)}.

    A separate call from _judge because it needs the reasoning, which _judge must not see.
    """
    items = "\n\n".join(
        f"ITEM {r['arg_id']}\nARGUMENT: {answering.get(r['rebuts'], '')}\n"
        f"REBUTTAL: {r['claim']} {r['reasoning']}" for r in rebuttals
    )
    out = ask("fast", OppositionOutput, load_prompt("opposes").format(items=items))
    return {c.arg_id.replace("ITEM", "").strip(): (c.opposes, c.reason) for c in out.checks}


def grounding_rate(verdicts: list[Verdict]) -> float:
    """Share of claims that passed. No claims at all counts as 0, not as perfect."""
    return sum(v["grounded"] for v in verdicts) / len(verdicts) if verdicts else 0.0
