"""The verifier is the product's whole promise, so it gets the most tests."""

import pytest

from src.agents.schemas import JudgeOutput, Judgement
from src.verifier import grounding
from src.verifier.grounding import grounding_rate, locate, verify

TEXT = "12. We hold that the limitation period\nbegins from the date of  knowledge, and not\nfrom registration. The appeal is allowed."
CHUNKS = [{"chunk_id": "case:0", "text": TEXT, "source": "case"}]
GOOD = "the limitation period begins from the date of knowledge"


def claim(arg_id="A1.1", chunk_id="case:0", quote=GOOD, citations=None):
    cites = [{"chunk_id": chunk_id, "quote": quote}] if citations is None else citations
    return {"arg_id": arg_id, "claim": "c", "reasoning": "r", "citations": cites, "rebuts": ""}


@pytest.fixture
def judge(monkeypatch):
    """A judge that approves everything and remembers what it was asked."""
    calls = []

    def fake(tier, schema, prompt):
        calls.append(prompt)
        ids = [line.split()[1] for line in prompt.splitlines() if line.startswith("ITEM ")]
        return JudgeOutput(judgements=[Judgement(arg_id=i, supported=True, reason="ok") for i in ids])

    monkeypatch.setattr(grounding, "ask", fake)
    return calls


def test_quote_is_found_across_line_breaks_and_span_maps_to_original_text():
    start, end = locate(GOOD, TEXT)
    assert " ".join(TEXT[start:end].split()) == GOOD


def test_one_changed_word_is_not_a_match():
    assert locate(GOOD.replace("begins", "ends"), TEXT) is None


def test_ellipsis_parts_must_appear_in_order():
    assert locate("limitation period begins ... The appeal is allowed", TEXT)
    assert locate("The appeal is allowed ... limitation period begins", TEXT) is None


def test_tiny_or_empty_quotes_are_rejected():
    assert locate("the", TEXT) is None
    assert locate("", TEXT) is None
    assert locate("...", TEXT) is None


def test_characters_that_change_length_when_lowercased_do_not_shift_the_span():
    text = "İİİ " + TEXT
    start, end = locate(GOOD, text)
    assert " ".join(text[start:end].split()) == GOOD


def test_real_citation_passes(judge):
    assert verify([claim()], CHUNKS)[0]["grounded"]


@pytest.mark.parametrize("bad, reason", [
    (claim(chunk_id=""), "never retrieved"),
    (claim(chunk_id="invented:9"), "never retrieved"),
    (claim(quote="The accused shall be acquitted of every charge"), "do not appear"),
    (claim(citations=[]), "No source"),
])
def test_fabrications_fail_without_spending_an_llm_call(judge, bad, reason):
    verdict = verify([bad], CHUNKS)[0]
    assert not verdict["grounded"] and reason in verdict["reason"]
    assert judge == []


def test_one_bad_citation_fails_a_claim_that_also_has_a_good_one(judge):
    mixed = claim(citations=[{"chunk_id": "case:0", "quote": GOOD}, {"chunk_id": "x", "quote": GOOD}])
    assert not verify([mixed], CHUNKS)[0]["grounded"]


def test_claim_the_judge_forgets_is_not_approved(monkeypatch):
    monkeypatch.setattr(grounding, "ask", lambda *a: JudgeOutput(judgements=[]))
    assert not verify([claim()], CHUNKS)[0]["grounded"]


def test_judge_cannot_rescue_a_fabrication(monkeypatch):
    approve = JudgeOutput(judgements=[Judgement(arg_id=i, supported=True, reason="ok") for i in ("A1.1", "A1.2")])
    monkeypatch.setattr(grounding, "ask", lambda *a: approve)
    good, bad = verify([claim(), claim("A1.2", chunk_id="")], CHUNKS)
    assert good["grounded"] and not bad["grounded"]


def test_no_claims_is_zero_percent_not_one_hundred():
    assert grounding_rate([]) == 0.0
