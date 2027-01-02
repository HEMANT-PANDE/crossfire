"""Run the real graph with a fake LLM and fake search. Checks the loop, not the prose."""

import re

import pytest

from src.agents import nodes
from src.agents.graph import run_brief
from src.agents.schemas import (
    Attack, AttackQueries, CounselOutput, DraftArgument, DraftCitation, DraftRebuttal, JudgeOutput, Judgement,
    OpposingOutput, Opposition, OppositionOutput, Queries,
)
from src.agents.state import merge_chunks
from src.retrieval.store import Hit
from src.verifier import grounding

QUOTE = "the limitation period begins from the date of knowledge"


class FakeWorld:
    """Counsel cites badly for the first `bad_passes` passes, then behaves."""

    opposes = True

    def __init__(self, bad_passes):
        self.bad_passes, self.searches, self.prompts = bad_passes, 0, []

    def retrieve(self, query, limit=None):
        self.searches += 1
        n = self.searches
        return [Hit(f"case{n}:0", f"Held: {QUOTE}. Number {n}.", f"case{n}", 1.0)]

    def ask(self, tier, schema, prompt, attempts=5):
        self.prompts.append((schema.__name__, prompt))
        labels = re.findall(r"^\[(S\d+)\]", prompt, re.M)
        if schema is Queries:
            return Queries(support_query=f"s{self.searches}", counter_query="c")
        if schema is CounselOutput:
            bad = sum(s == "CounselOutput" for s, _ in self.prompts) <= self.bad_passes
            count = int(re.search(r"exactly (\d+)", prompt)[1])
            # Argument 1 is good (unless counsel never improves, bad_passes=99);
            # the rest invent their source while "bad".
            return CounselOutput(arguments=[
                DraftArgument(claim=f"claim {i}", reasoning="r", citations=[
                    DraftCitation(source="S99" if bad and (i or self.bad_passes == 99) else labels[0], quote=QUOTE)])
                for i in range(count)])
        if schema is AttackQueries:
            return AttackQueries(attacks=[Attack(rebuts=t, query=f"against {t}")
                                          for t in re.findall(r"^\[(A[\d.]+)\]", prompt, re.M)])
        if schema is OpposingOutput:
            return OpposingOutput(rebuttals=[
                DraftRebuttal(weakness="w", claim="no", reasoning="r", rebuts=t,
                              citations=[DraftCitation(source=labels[0], quote=QUOTE)])
                for t in re.findall(r"^\[(A[\d.]+)\]", prompt, re.M)])
        ids = re.findall(r"^ITEM (\S+)", prompt, re.M)
        if schema is OppositionOutput:
            return OppositionOutput(checks=[
                Opposition(arg_id=i, opposes=self.opposes, reason="repeats it") for i in ids])
        return JudgeOutput(judgements=[Judgement(arg_id=i, supported=True, reason="ok") for i in ids])


@pytest.fixture
def world(monkeypatch):
    def make(bad_passes):
        w = FakeWorld(bad_passes)
        monkeypatch.setattr(nodes, "ask", w.ask)
        monkeypatch.setattr(nodes, "retrieve", w.retrieve)
        monkeypatch.setattr(grounding, "ask", w.ask)
        return w
    return make


def test_clean_run_takes_one_pass(world):
    world(0)
    brief = run_brief("facts", ["issue"])
    assert brief["passes"] == 1 and brief["grounding_rate"] == 1.0 and not brief["unresolved"]
    assert [e["node"] for e in brief["trace"]] == [
        "researcher", "counsel", "opposing_counsel", "verifier", "finalize"]


def test_failure_triggers_a_retry_that_keeps_verified_work(world):
    w = world(1)
    brief = run_brief("facts", ["issue"])
    assert brief["passes"] == 2 and brief["grounding_rate"] == 1.0
    ids = [a["arg_id"] for a in brief["arguments"]]
    assert ids == ["A1.1", "A2.1", "A2.2"], "the pass-1 argument that passed must survive"
    # Its citation must still resolve even though pass 2 searched again.
    assert brief["arguments"][0]["citations"][0]["chunk_id"] in brief["sources"]
    second = [p for name, p in w.prompts if name == "CounselOutput"][1]
    assert "never retrieved" in second, "counsel must be told why its claims were rejected"


def test_every_surviving_argument_has_exactly_one_rebuttal(world):
    world(1)
    brief = run_brief("facts", ["issue"])
    assert sorted(r["rebuts"] for r in brief["rebuttals"]) == sorted(a["arg_id"] for a in brief["arguments"])


def test_gives_up_honestly_when_retries_run_out(world):
    world(99)
    brief = run_brief("facts", ["issue"])
    assert brief["passes"] == 3, "max_retries=2 means three passes"
    assert brief["unresolved"] and all(u["reason"] for u in brief["unresolved"])
    failed = [a["arg_id"] for a in brief["arguments"] if not a["grounded"]]
    assert failed and set(failed) <= {u["arg_id"] for u in brief["unresolved"]}


def test_replaced_claims_stay_on_the_record(world):
    world(1)
    trace = run_brief("facts", ["issue"])["trace"]
    rejected = [d for e in trace if e["node"] == "verifier" for d in e["detail"]]
    assert len(rejected) == 2


def test_no_arguments_at_all_ends_cleanly(world, monkeypatch):
    w = world(0)
    empty = {CounselOutput: CounselOutput(arguments=[])}
    monkeypatch.setattr(nodes, "ask", lambda t, s, p, **k: empty.get(s) or w.ask(t, s, p))
    brief = run_brief("facts", ["issue"])
    assert brief["arguments"] == [] and brief["grounding_rate"] == 0.0


def test_progress_events_arrive_in_order(world):
    world(0)
    seen = []
    brief = run_brief("facts", ["issue"], on_event=seen.append)
    assert seen == brief["trace"]


def test_braces_in_the_case_do_not_break_prompts(world):
    world(0)
    assert run_brief("facts with {braces} and {side}", ["{issue}"])["arguments"]


def test_merge_chunks_appends_without_duplicates():
    a, b = ({"chunk_id": i, "text": "", "source": ""} for i in "ab")
    assert merge_chunks([a], [b, a]) == [a, b]
    assert merge_chunks([], [a, b, a]) == [a, b], "both searches finding one passage must not store it twice"


def test_a_rebuttal_that_agrees_with_us_is_rejected(world):
    """Regression: true, well-quoted rebuttals that repeated our argument once scored 100%."""
    w = world(0)
    w.opposes = False
    brief = run_brief("facts", ["issue"])
    assert brief["passes"] == 3  # it retried, then gave up honestly
    assert {u["arg_id"][0] for u in brief["unresolved"]} == {"R"}
    assert all("Does not oppose" in u["reason"] for u in brief["unresolved"])


def test_each_retry_shows_opposing_counsel_new_passages(world):
    """Regression: three passes over the same passages produced 18 rejected rebuttals."""
    w = world(0)
    w.opposes = False
    brief = run_brief("facts", ["issue"])
    shown = [set(re.findall(r"^\[(S\d+)\]", p, re.M)) for n, p in w.prompts if n == "OpposingOutput"]
    authority = {"S1"}  # every argument cites it, so it is shown every time
    assert len(shown) == 3 and all(authority < s for s in shown)
    assert not (shown[0] & shown[1]) - authority and not (shown[1] & shown[2]) - authority


def test_a_real_quote_credited_to_the_neighbouring_source_is_corrected():
    chunks = [{"chunk_id": "a", "text": "nothing relevant here", "source": "x"},
              {"chunk_id": "b", "text": QUOTE, "source": "x"}]
    draft = lambda label: [DraftArgument(claim="c", reasoning="r",
                                         citations=[DraftCitation(source=label, quote=QUOTE)])]
    fixed = lambda label: nodes._to_arguments(
        draft(label), "A", {"retrieved": chunks, "retry_count": 0}, ["a", "b"])[0]["citations"][0]["chunk_id"]
    assert fixed("S1") == "b"      # right words, wrong label
    assert fixed("[S2] X v. Y") == "b"
    assert fixed("S99") == ""      # a source we never showed is still a fabrication
