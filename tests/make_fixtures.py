"""Generate test PDFs: one with a real text layer, one that is a fake scan.

We need a scanned PDF to prove the OCR path works, and hunting for a real one
wastes time we do not have. So we manufacture one: render text to an image,
wrap the image in a PDF. The result has no text layer at all, which is exactly
what a scanner produces - so it exercises the same code path a real scan would.

Deterministic, committed, no external download. Run once:
    python tests/make_fixtures.py
"""

import io
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

OUT = Path("tests/fixtures")

SAMPLE = """IN THE SUPREME COURT OF INDIA
CIVIL APPELLATE JURISDICTION

Mehta Industries Private Limited  ... Appellant
versus
State Bank of Commerce  ... Respondent

JUDGMENT

1. This appeal arises out of proceedings under Section 138 of the
Negotiable Instruments Act, 1881. The cheque in question was
dishonoured for insufficiency of funds on 14 March 2019.

2. The appellant contends that the statutory notice was not served
within the period prescribed, and that the complaint was therefore
barred by limitation under Section 142 of the said Act.

3. Having considered the record, we are satisfied that the notice was
dispatched within thirty days of the return of the cheque. The appeal
is accordingly dismissed."""


def _font(size: int):
    """Arial if Windows has it, otherwise PIL's default."""
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def make_text_pdf(path: Path) -> None:
    """A normal digital PDF: text is embedded and extractable."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(60, 60, 540, 760), SAMPLE, fontsize=11)
    doc.save(path)
    doc.close()


def make_scanned_pdf(path: Path) -> None:
    """A fake scan: the page is one flat image, so there is no text layer."""
    # A4-ish at ~200 DPI. Big enough that 28pt text OCRs cleanly.
    img = Image.new("RGB", (1654, 2339), "white")
    draw = ImageDraw.Draw(img)
    font = _font(28)

    y = 120
    for line in SAMPLE.split("\n"):
        draw.text((120, y), line, fill="black", font=font)
        y += 46

    buf = io.BytesIO()
    img.save(buf, format="PNG")

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(pymupdf.Rect(0, 0, 595, 842), stream=buf.getvalue())
    doc.save(path)
    doc.close()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    make_text_pdf(OUT / "digital.pdf")
    make_scanned_pdf(OUT / "scanned.pdf")
    print(f"fixtures written to {OUT.resolve()}")
