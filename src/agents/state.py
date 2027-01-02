"""The shared state every agent reads, and the rules for merging updates into it.

THE RULE: state holds what more than one node needs, or what must survive a
retry. Everything else is a local variable inside the node.

THREE KEYS HAVE REDUCERS, AND THE REASON IS DIFFERENT FOR EACH:

  retrieved - a claim that passed in pass 1 still cites a pass-1 chunk. If pass 2
              OVERWROTE the pool, that good citation would suddenly point at
              nothing. So new chunks are merged in, never swapped in.
  trace     - a log. Each node adds its own line without seeing the others.
  counter_seen - a retry must read NEW passages, so each pass adds to this list.

Everything else uses LangGraph's default: the returned value replaces the old one.
"""

import operator
from typing import Annotated, TypedDict


class Chunk(TypedDict):
    chunk_id: str
    text: str
    source: str


class Citation(TypedDict):
    chunk_id: str  # "" when the model cited a source we never gave it
    quote: str     # the exact words the model says support the claim


class Argument(TypedDict):
    arg_id: str  # "A<pass>.<n>" for counsel, "R<pass>.<n>" for opposing counsel
    claim: str
    reasoning: str
    citations: list[Citation]
    rebuts: str  # arg_id being answered; "" for counsel's own arguments


class Verdict(TypedDict):
    arg_id: str
    grounded: bool
    reason: str
    spans: list[list[int] | None]  # [start, end] of each quote in its chunk


def merge_chunks(old: list[Chunk], new: list[Chunk]) -> list[Chunk]:
    """Append chunks we have not seen. Order is stable, so "S3" always means S3."""
    merged = {c["chunk_id"]: c for c in old}
    for c in new:  # new can repeat itself: both searches often find the same passage
        merged.setdefault(c["chunk_id"], c)
    return list(merged.values())


class BriefState(TypedDict):
    # Input
    case_facts: str
    issues: list[str]
    side: str      # "petitioner" or "respondent": who we act for
    position: str  # optional: what the user wants to argue

    # Research
    support_query: str
    counter_query: str
    retrieved: Annotated[list[Chunk], merge_chunks]
    support_ids: list[str]  # the chunks THIS pass shows to counsel
    counter_ids: list[str]  # the chunks THIS pass shows to opposing counsel

    counter_seen: Annotated[list[str], operator.add]  # everything opposing counsel was ever shown

    # Argument and verification
    arguments: list[Argument]
    rebuttals: list[Argument]
    verdicts: list[Verdict]
    unresolved: list[dict]  # claims still failing when we stopped

    # Control
    retry_count: int
    max_retries: int
    trace: Annotated[list[dict], operator.add]
