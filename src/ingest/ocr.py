"""OCR for pages that have no extractable text layer.

Why 300 DPI: it is the accepted floor for reliable OCR of body text. At the
72 DPI a PDF renders by default, character strokes collapse into each other and
Tesseract starts guessing. At 600 DPI you double the render time and memory for
accuracy gains you cannot measure. 300 is the knee of that curve.
"""

import io

import pytesseract
from PIL import Image

from src.config import settings

if settings.tesseract_cmd:
    # Only needed when the installer did not add Tesseract to PATH (common on Windows).
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd

OCR_DPI = 300


def ocr_page(page) -> str:
    """Render one PyMuPDF page to an image and read the text off it."""
    pixmap = page.get_pixmap(dpi=OCR_DPI)
    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
    return pytesseract.image_to_string(image)
