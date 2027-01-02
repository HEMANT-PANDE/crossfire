"""The agents. Each takes the state and returns only the keys it changed.

WHAT A RETRY DOES: it keeps every claim that passed and redoes only the ones that
failed. Starting over would throw away verified work and pay to re-prove it.
"""

import re
import time
from functools import wraps

from langchain_core.callbacks import get_usage_metadata_callback

from src.agents.prompts import load_prompt
from src.agents.schemas import AttackQueries, CounselOutput, OpposingOutput, Queries
from src.agents.state import Argument, BriefState, Chunk, Citation, merge_chunks
from src.config import settings
from src.llm.router import ask, cost_usd
from src.retrieval.hybrid import retrieve
from src.retrieval.titles import title_of
from src.verifier.grounding import grounding_rate, locate, verify


def traced(name: str):
    """Add one trace line per node run: what it did, how long it took, what it used.

    The node returns its summary under "note"; this turns that into the log entry.
    The same log drives the live progress in the UI and the numbers in the evals.
    """
    def wrap(fn):
        @wraps(fn)
        def inner(state: BriefState) -> dict:
            started = time.perf_counter()
            with get_usage_metadata_callback() as usage:
                update = fn(state)
            used = usage.usage_metadata.values()
            event = {
                "node": name,
                "pass": update.get("retry_count", state["retry_count"]) + 1,
                "ms": round((time.perf_counter() - started) * 1000),
                "tokens_in": sum(u["input_tokens"] for u in used),
                "tokens_out": sum(u["output_tokens"] for u in used),
                "cost_usd": cost_usd(usage.usage_metadata),
                "note": update.pop("note"),
                "detail": update.pop("detail", []),
            }
            return {**update, "trace": [event]}
        return inner
    return wrap


# --- small helpers -----------------------------------------------------------

def _passed(state: BriefState) -> set[str]:
    return {v["arg_id"] for v in state["verdicts"] if v["grounded"]}


def _failures(state: BriefState, arguments: list[Argument]) -> str:
    """Tell the agent what was rejected and why, so it does not repeat itself."""
    bad = {v["arg_id"]: v["reason"] for v in state["verdicts"] if not v["grounded"]}
    lines = [f"- {a['claim']} (rejected: {bad[a['arg_id']]})" for a in arguments if a["arg_id"] in bad]
    if not lines:
        return ""
    return "\nREJECTED IN THE LAST ATTEMPT. Do not repeat these mistakes:\n" + "\n".join(lines)


def _sources(state: BriefState, ids: list[str]) -> str:
    """Format chunks as [S1], [S2]... numbered by their place in the whole pool.

    Short labels because models miscopy ids like "012_2025_4_197_203_EN:4", and a
    typo would look like a fabrication.
    """
    return "\n\n".join(
        f"[S{i}] {title_of(c['source'])}\n{c['text']}"
        for i, c in enumerate(state["retrieved"], start=1)
        if c["chunk_id"] in ids
    )


def _to_arguments(drafts, prefix: str, state: BriefState, ids: list[str]) -> list[Argument]:
    """Model output -> our shape. A label we never showed becomes chunk_id ""."""
    shown = [c for c in state["retrieved"] if c["chunk_id"] in ids]

    def source_of(cite) -> str:
        """The chunk a quote is really in. Models often copy a passage perfectly and then
        credit its neighbour, so if the words are in another source we showed, use that one."""
        label = re.search(r"S\d+", cite.source.upper())  # "[S2] X v. Y" also means S2
        labelled = labels.get(label[0], "") if label else ""
        if not labelled:
            return ""  # an invented source stays invented, however good the quote
        holders = [c["chunk_id"] for c in shown if locate(cite.quote, c["text"])]
        return labelled if labelled in holders or not holders else holders[0]

    labels = {
        f"S{i}": c["chunk_id"]
        for i, c in enumerate(state["retrieved"], start=1)
        if c["chunk_id"] in ids
    }
    return [
        Argument(
            arg_id=f"{prefix}{state['retry_count'] + 1}.{n}",
            claim=d.claim,
            reasoning=d.reasoning,
            citations=[
                Citation(chunk_id=source_of(c), quote=c.quote)
                for c in d.citations
            ],
            rebuts=getattr(d, "rebuts", "").strip("[] "),
        )
        for n, d in enumerate(drafts, start=1)
    ]


def _case(state: BriefState) -> dict:
    return {
        "side": state["side"],
        "facts": state["case_facts"],
        "issues": "\n".join(f"- {i}" for i in state["issues"]) or "- not stated",
        "position": state["position"] or "the strongest available",
    }


# --- nodes -------------------------------------------------------------------

@traced("researcher")
def researcher(state: BriefState) -> dict:
    """Write two queries, one for each side, and fetch what they find.

    Two queries because one query for "our" precedent would leave opposing counsel
    arguing from sources chosen to help us. That is a strawman, not a stress test.
    """
    is_retry = bool(state["support_query"])
    feedback = ""
    if is_retry:
        feedback = (
            f"\nLAST QUERIES, which did not find good enough sources:\n"
            f"- support: {state['support_query']}\n- counter: {state['counter_query']}\n"
            + _failures(state, state["arguments"] + state["rebuttals"])
            + "\nWrite queries that take a different angle."
        )

    queries = ask("fast", Queries, load_prompt("researcher").format(**_case(state), feedback=feedback))
    support = retrieve(queries.support_query, settings.chunks_per_side)
    counter = retrieve(queries.counter_query, settings.chunks_per_side)
    found = [Chunk(chunk_id=h.chunk_id, text=h.text, source=h.source) for h in support + counter]

    return {
        "support_query": queries.support_query,
        "counter_query": queries.counter_query,
        "retrieved": found,  # merged into the pool by merge_chunks
        "support_ids": [h.chunk_id for h in support],
        "counter_ids": [h.chunk_id for h in counter],
        "retry_count": state["retry_count"] + is_retry,
        "note": f"Found {len({c['chunk_id'] for c in found})} passages in "
                f"{len({c['source'] for c in found})} judgments",
        "detail": [f"For us: {queries.support_query}", f"Against us: {queries.counter_query}"],
    }


@traced("counsel")
def counsel(state: BriefState) -> dict:
    kept = [a for a in state["arguments"] if a["arg_id"] in _passed(state)]
    needed = settings.num_arguments - len(kept)
    if needed <= 0:
        return {"arguments": kept, "note": "All arguments already verified"}

    out = ask("reason", CounselOutput, load_prompt("counsel").format(
        **_case(state),
        count=needed,
        sources=_sources(state, state["support_ids"]),
        feedback=_failures(state, state["arguments"]) + _already_made(kept),
    ))
    new = _to_arguments(out.arguments[:needed], "A", state, state["support_ids"])
    return {
        "arguments": kept + new,
        "note": f"Wrote {len(new)} arguments" + (f", kept {len(kept)} verified" if kept else ""),
    }


def _already_made(kept: list[Argument]) -> str:
    if not kept:
        return ""
    return "\nALREADY MADE. Write different arguments:\n" + "\n".join(f"- {a['claim']}" for a in kept)


def _counter_sources(state: BriefState, targets: list[Argument]) -> list[Chunk]:
    """What opposing counsel reads: the authority each argument rests on, plus new passages.

    The argument's own authority is always included, because "that ruling turned on facts we
    do not have" is often the best rebuttal. Everything else must be unseen: when retries
    re-read the same passages, they failed the same way every time.
    """
    queries = ask("fast", AttackQueries, load_prompt("attack").format(
        **_case(state),
        arguments="\n".join(f"[{a['arg_id']}] {a['claim']}" for a in targets),
        feedback=_failures(state, state["rebuttals"]),
    ))
    pool = {c["chunk_id"]: c for c in state["retrieved"]}
    cited = {c["chunk_id"] for a in targets for c in a["citations"]} & pool.keys()
    seen = set(state["counter_seen"]) | cited

    fresh: dict[str, Chunk] = {}
    for attack in queries.attacks[:len(targets)]:
        hits = retrieve(attack.query, settings.chunks_per_attack + len(seen) + len(fresh))
        new = [h for h in hits if h.chunk_id not in seen and h.chunk_id not in fresh]
        for h in new[:settings.chunks_per_attack]:
            fresh[h.chunk_id] = Chunk(chunk_id=h.chunk_id, text=h.text, source=h.source)
    for i in state["counter_ids"]:  # the researcher's broader search fills what room is left
        if i not in seen:
            fresh.setdefault(i, pool[i])
    return ([pool[i] for i in sorted(cited)] + list(fresh.values()))[:settings.max_counter_chunks]


@traced("opposing_counsel")
def opposing_counsel(state: BriefState) -> dict:
    """Answer every argument that does not already have a verified rebuttal."""
    live = {a["arg_id"] for a in state["arguments"]}
    # A rebuttal to an argument that was replaced is answering nobody.
    kept = [r for r in state["rebuttals"] if r["arg_id"] in _passed(state) and r["rebuts"] in live]
    answered = {r["rebuts"] for r in kept}
    targets = [a for a in state["arguments"] if a["arg_id"] not in answered]
    if not targets:
        return {"rebuttals": kept, "note": "All rebuttals already verified"}

    shown = _counter_sources(state, targets)
    ids = [c["chunk_id"] for c in shown]
    state = {**state, "retrieved": merge_chunks(state["retrieved"], shown)}
    out = ask("reason", OpposingOutput, load_prompt("opposing").format(
        **_case(state),
        arguments="\n".join(f"[{a['arg_id']}] {a['claim']} {a['reasoning']}" for a in targets),
        sources=_sources(state, ids),
        feedback=_failures(state, state["rebuttals"]),
    ))
    target_ids = {a["arg_id"] for a in targets}
    new = [r for r in _to_arguments(out.rebuttals, "R", state, ids)
           if r["rebuts"] in target_ids]
    return {
        "rebuttals": kept + new,
        "retrieved": shown,
        "counter_seen": ids,
        "note": f"Wrote {len(new)} rebuttals" + (f", kept {len(kept)} verified" if kept else ""),
    }


@traced("verifier")
def verifier(state: BriefState) -> dict:
    """Check the new claims. Claims that already passed keep their verdict."""
    claims = state["arguments"] + state["rebuttals"]
    old = {v["arg_id"]: v for v in state["verdicts"] if v["grounded"]}
    fresh = [c for c in claims if c["arg_id"] not in old]
    answering = {a["arg_id"]: f"{a['claim']} {a['reasoning']}" for a in state["arguments"]}
    new = {v["arg_id"]: v for v in verify(fresh, state["retrieved"], answering)}
    verdicts = [old.get(c["arg_id"]) or new[c["arg_id"]] for c in claims]

    text = {c["arg_id"]: c["claim"] for c in claims}
    return {
        "verdicts": verdicts,
        "note": f"{sum(v['grounded'] for v in verdicts)} of {len(verdicts)} claims verified",
        # Rejected claims are logged here, so a claim replaced on retry still
        # leaves a record. Nothing is dropped quietly.
        "detail": [f"Rejected {v['arg_id']}: {text[v['arg_id']]} ({v['reason']})"
                   for v in new.values() if not v["grounded"]],
    }


@traced("finalize")
def finalize(state: BriefState) -> dict:
    """Collect whatever is still unverified, with the reason, for the user to see."""
    claims = {c["arg_id"]: c for c in state["arguments"] + state["rebuttals"]}
    unresolved = [
        {"arg_id": v["arg_id"], "claim": claims[v["arg_id"]]["claim"], "reason": v["reason"]}
        for v in state["verdicts"] if not v["grounded"]
    ]
    return {
        "unresolved": unresolved,
        "note": f"{len(unresolved)} claims left unverified" if unresolved else "Every claim verified",
    }


def route_after_verifier(state: BriefState) -> str:
    """The decision that makes this a graph. Returns the name of the next stop."""
    if grounding_rate(state["verdicts"]) >= settings.grounding_threshold:
        return "finalize"
    if state["retry_count"] >= state["max_retries"]:
        return "finalize"  # out of retries: report the gaps instead of looping
    return "retry"
