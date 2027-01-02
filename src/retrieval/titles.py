"""Turn a file name like "012_2025_4_197_203_EN" into a citation a lawyer can use.

The judgment's own first lines hold the case name, and the file name holds the
official report reference: [2025] 4 S.C.R. 197.
"""

import re
from functools import lru_cache

from src.retrieval.hybrid import _corpus

CASE_NO = re.compile(
    r"\((?:Civil|Criminal|Writ|Special|Miscellaneous|Contempt|Transfer|Review|Arbitration).{0,60}?\d", re.I
)


@lru_cache(maxsize=1)
def _openings() -> dict[str, str]:
    return {c["source"]: c["text"][:900] for c in _corpus().chunks if c["chunk_id"].endswith(":0")}


@lru_cache(maxsize=None)
def title_of(source: str) -> str:
    opening = " ".join(_openings().get(source, "").split())
    match = CASE_NO.search(opening)
    name = opening[:match.start()].strip() if match else ""
    # Long party lists repeat after the title; the first "X v. Y" is enough.
    name = re.split(r"\s(?:R\d+( to R\d+)?:)|\(D\)", name)[0].strip()
    if len(name) > 110:
        name = name[:107].rsplit(" ", 1)[0] + "..."
    ref = re.match(r"\d+_(\d{4})_(\d+)_(\d+)_", source)
    report = f"[{ref[1]}] {ref[2]} S.C.R. {ref[3]}" if ref else source
    return f"{name}, {report}" if name else report
