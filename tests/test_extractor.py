"""The whole case must reach the model: a fact on the last page counts as much as page 1."""

import pytest

from src.config import settings
from src.ingest import extractor
from src.llm import router


class FakeModel:
    def with_structured_output(self, *args, **kwargs):
        return self

    def invoke(self, prompt):
        self.prompt = prompt
        return {"parsed": extractor.CaseMetadata(case_facts="Summary.", key_facts=["Sold on 1 May"])}


def test_last_page_of_a_full_length_file_reaches_the_model(monkeypatch):
    model = FakeModel()
    monkeypatch.setattr(router, "get_llm", lambda tier: model)
    extractor.extract_metadata("x" * (settings.max_pages * 4_300) + " LAST FACT")
    assert "LAST FACT" in model.prompt


def test_key_facts_reach_the_agents_even_if_the_summary_drops_them(monkeypatch):
    monkeypatch.setattr(router, "get_llm", lambda tier: FakeModel())
    assert "Sold on 1 May" in extractor.extract_metadata("a case").case_facts


def test_a_file_that_is_too_long_is_refused_not_cut(monkeypatch):
    monkeypatch.setattr(router, "get_llm", lambda tier: FakeModel())
    with pytest.raises(ValueError, match="too long"):
        extractor.extract_metadata("x" * (settings.max_case_tokens * 4))
