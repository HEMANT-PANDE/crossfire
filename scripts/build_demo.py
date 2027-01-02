"""Create the sample cases: write each PDF, run the REAL pipeline, save the result.

The people and companies are invented. The judgments the agents cite are real.
Nothing in the saved brief is edited by hand, including claims that failed.

Run:  python scripts/build_demo.py [id ...]
"""

import json
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.agents.graph import run_brief  # noqa: E402
from src.ingest.extractor import extract_metadata  # noqa: E402
from src.ingest.parser import parse_pdf  # noqa: E402

OUT = Path("demo")

CASES = {
    "abetment-quashing": {
        "summary": "Recovery agents accused of abetting a borrower's suicide ask for the chargesheet to be quashed.",
        "side": "petitioner",
        "text": """IN THE HIGH COURT OF JUDICATURE AT MADRAS
CRIMINAL ORIGINAL JURISDICTION

R. Karthikeyan and Another  ... Petitioners
versus
State, represented by the Inspector of Police, and Another  ... Respondents

PETITION UNDER SECTION 482 OF THE CODE OF CRIMINAL PROCEDURE, 1973

1. The petitioners are employees of a private finance company. The second
respondent is the wife of the deceased, S. Murugan, who had borrowed
Rs. 4,50,000 from the company in January 2021 and stopped repaying it in
November 2021.

2. On 3 March 2022 the petitioners visited the home of the deceased and asked
for the overdue instalments. The second respondent alleges that they used
abusive language and told him he should be ashamed to show his face.

3. On 29 March 2022, twenty-six days after that visit, the deceased took his
own life. A note recovered by the police names both petitioners and says he
could not bear the humiliation. There was no contact between the petitioners
and the deceased between 3 March and 29 March 2022.

4. A chargesheet has been filed against the petitioners for the offence under
Section 306 of the Indian Penal Code, 1860. The note was sent for handwriting
comparison and the report is awaited.

5. The petitioners submit that, even if every allegation is accepted, there was
no instigation, no intention to drive the deceased to suicide, and no proximate
act on their part. They were performing their duty of recovering a lawful debt.

ISSUES
(a) Whether the allegations, taken at their highest, disclose abetment of
suicide under Section 306 read with Section 107 of the Indian Penal Code.
(b) Whether the chargesheet should be quashed under Section 482 of the Code
of Criminal Procedure.""",
    },
    "plaint-rejection": {
        "summary": "A plaintiff fights to keep a property suit alive after it was rejected as time-barred.",
        "side": "petitioner",
        "text": """IN THE HIGH COURT OF KARNATAKA AT BENGALURU
CIVIL APPELLATE JURISDICTION

Lakshmi Narayan Rao  ... Appellant (Plaintiff)
versus
Prakash Shetty and Others  ... Respondents (Defendants)

APPEAL AGAINST REJECTION OF PLAINT UNDER ORDER VII RULE 11 CPC

1. The appellant owns a house site in Mysuru, bought by registered sale deed in
1998. He worked abroad from 2004 and gave the first respondent a power of
attorney in 2005, limited to managing the property and paying taxes.

2. In 2011 the first respondent, acting on that power of attorney, executed a
registered sale deed of the site in favour of his own brother, the second
respondent. The appellant was not told of this and received no money.

3. The appellant returned to India in December 2019. He states in the plaint that
he first learned of the sale on 14 January 2020, when he applied for an
encumbrance certificate. He sued on 2 September 2021 for a declaration that the
sale deed is not binding on him and for recovery of possession.

4. The respondents applied under Order VII Rule 11(d) of the Code of Civil
Procedure, 1908. They argued that the sale deed was registered in 2011, that
registration is notice to the world, and that the suit was barred by limitation.

5. The trial court accepted this, held that the appellant must be taken to have
known of the sale in 2011, and rejected the plaint without recording evidence.

ISSUES
(a) Whether a plaint can be rejected under Order VII Rule 11 as barred by
limitation when the date of knowledge is pleaded and disputed.
(b) Whether the court may look beyond the averments in the plaint at that stage.""",
    },
}


def write_pdf(text: str, path: Path) -> None:
    doc = pymupdf.open()
    paragraphs, page, y = text.split("\n\n"), None, 0
    for para in paragraphs:
        height = 16 * (para.count("\n") + 1) + 14
        if page is None or y + height > 780:
            page, y = doc.new_page(), 60
        page.insert_textbox(pymupdf.Rect(60, y, 540, y + height), para, fontsize=11)
        y += height
    doc.save(path)
    doc.close()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    OUT.mkdir(exist_ok=True)
    for demo_id in sys.argv[1:] or CASES:
        spec = CASES[demo_id]
        pdf = OUT / f"{demo_id}.pdf"
        write_pdf(spec["text"], pdf)
        doc = parse_pdf(pdf)
        case = {
            "filename": pdf.name, "pages": len(doc.pages), "ocr_pages": doc.ocr_page_count,
            **extract_metadata(doc.text).model_dump(),
        }
        print(f"\n{demo_id}: {case['case_title']}")
        brief = run_brief(
            case["case_facts"], case["issues"], spec["side"],
            on_event=lambda e: print(f"  pass {e['pass']} {e['node']:17} {e['ms']:>6} ms  {e['note']}",
                                     *(f"\n      {d}" for d in e["detail"]), flush=True),
        )
        (OUT / f"{demo_id}.json").write_text(
            json.dumps({"id": demo_id, "summary": spec["summary"], "case": case, "brief": brief},
                       indent=1, ensure_ascii=False),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
