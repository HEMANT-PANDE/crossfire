"""What each LLM call must return. Kept apart from state on purpose.

These are the MODEL'S shapes: it cites "S2" and never sees a real chunk id. The
state's shapes are OURS. Translating between the two in nodes.py is where a
made-up source gets caught.
"""

from pydantic import BaseModel, Field


class Queries(BaseModel):
    support_query: str = Field(description="Search query for precedent that helps our side")
    counter_query: str = Field(description="Search query for precedent that hurts our side")


class DraftCitation(BaseModel):
    source: str = Field(description="Source label exactly as given, e.g. 'S2'")
    quote: str = Field(description="One passage of 8-40 words copied verbatim from that source")


class DraftArgument(BaseModel):
    claim: str = Field(description="One-sentence legal proposition the quoted passage supports")
    reasoning: str = Field(description="2-3 sentences applying the proposition to our facts")
    citations: list[DraftCitation]


class CounselOutput(BaseModel):
    arguments: list[DraftArgument]


class Attack(BaseModel):
    rebuts: str = Field(description="Id of the argument being attacked, e.g. 'A1.2'")
    query: str = Field(description="Search query for precedent that hurts that argument")


class AttackQueries(BaseModel):
    attacks: list[Attack]


class DraftRebuttal(BaseModel):
    """Field ORDER matters: a model fills these in from top to bottom.

    Naming the weakness first makes it commit to an attack before it writes the claim.
    When it began with the claim, it copied whatever the sources said, which was
    usually our own argument.
    """
    rebuts: str = Field(description="Id of the argument being answered, e.g. 'A1.2'")
    weakness: str = Field(description="The fact in this case, or the limit in the rule, that hurts that argument")
    claim: str = Field(description="One-sentence proposition that hurts the argument and that the quoted passage supports")
    reasoning: str = Field(description="2-3 sentences on why the argument therefore fails or weakens on our facts")
    citations: list[DraftCitation]


class OpposingOutput(BaseModel):
    rebuttals: list[DraftRebuttal]


class Judgement(BaseModel):
    arg_id: str
    reason: str = Field(description="One short sentence")
    supported: bool


class JudgeOutput(BaseModel):
    judgements: list[Judgement]


class Opposition(BaseModel):
    arg_id: str
    reason: str = Field(description="One short sentence")
    opposes: bool


class OppositionOutput(BaseModel):
    checks: list[Opposition]
