"""Pull structured case metadata out of an unstructured judgment.

STRUCTURED OUTPUT, NOT TEXT PARSING. We hand the model a Pydantic schema and it
returns an object that already satisfies it. The alternative - asking for JSON
in a prompt and parsing the reply - fails constantly: markdown fences, trailing
commentary, a renamed key, a string where a list belongs. `with_structured_output`
pushes the schema into the provider's own constrained-decoding support, so the
shape is guaranteed before your code ever sees it. Validation at the boundary,
not three functions downstream.

WHY ONLY THE FIRST ~8000 CHARACTERS. Everything we want - court, parties, date,
the issues framed for decision - appears at the top of a judgment. Sending 60
pages to read a header would cost tokens and latency for nothing, and would
actually hurt accuracy by burying the relevant text in noise. Context management
means deciding what NOT to send.

This runs on the "fast" tier: extraction is a reading task, not a reasoning task.
"""

from pydantic import BaseModel, Field

from src.llm.router import get_llm

HEADER_CHARS = 8000

PROMPT = """You are extracting structured metadata from an Indian court judgment.

Use ONLY what is stated in the text. If a field is not present, leave it empty -
never guess a value, and never invent a citation. An empty field is correct;
a plausible-looking fabrication is a defect.

JUDGMENT:
{text}
"""


class CaseMetadata(BaseModel):
    case_title: str = Field(default="", description="Full case title, e.g. 'X v. Y'")
    court: str = Field(default="", description="Deciding court")
    date: str = Field(default="", description="Date of judgment as printed")
    petitioner: str = Field(default="")
    respondent: str = Field(default="")
    statutes_cited: list[str] = Field(
        default_factory=list,
        description="Acts and sections referenced, e.g. 'Section 138, NI Act'",
    )
    issues: list[str] = Field(
        default_factory=list,
        description="The legal questions the court set out to decide",
    )


def extract_metadata(text: str) -> CaseMetadata:
    """Extract case metadata from the opening section of a judgment."""
    llm = get_llm(tier="fast").with_structured_output(CaseMetadata)
    return llm.invoke(PROMPT.format(text=text[:HEADER_CHARS]))
