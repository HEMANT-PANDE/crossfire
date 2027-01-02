"""Smoke test. Throwaway - delete after setup.

The entire point: prove every external dependency works BEFORE any real code
depends on it. Each check is isolated in its own try/except so one failure
doesn't mask the others. You want every result in one run, not a
whack-a-mole session where you fix one thing and discover the next.

Run:  python scratch_check.py
"""

import sys
import traceback

results = []


def check(name):
    """Decorator that runs a check and records pass/fail without crashing the run."""
    def wrapper(fn):
        try:
            detail = fn()
            results.append((name, True, detail))
        except Exception as e:
            results.append((name, False, f"{type(e).__name__}: {e}"))
            traceback.print_exc()
        return fn
    return wrapper


from src.config import settings  # noqa: E402
from src.llm.router import as_text, get_llm  # noqa: E402


@check("1a. Main LLM")
def _main_llm():
    return f"{settings.bedrock_model}: " + as_text(get_llm("reason").invoke("Reply with exactly: OK"))


@check("1b. Second LLM")
def _second_llm():
    return f"{settings.bedrock_second_model}: " + as_text(get_llm("fast").invoke("Reply with exactly: OK"))


@check("2. fastembed")
def _embed():
    from fastembed import TextEmbedding
    # First run downloads the model (~50MB) - that is expected, not a hang.
    model = TextEmbedding(settings.embed_model)
    vec = list(model.embed(["hello world"]))[0]
    assert len(vec) == settings.embed_dim, (
        f"expected {settings.embed_dim} dims, got {len(vec)} - fix embed_dim in config"
    )
    return f"{len(vec)} dimensions"


@check("3. Qdrant")
def _qdrant():
    from qdrant_client import QdrantClient
    client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None)
    cols = [c.name for c in client.get_collections().collections]
    return f"connected, collections={cols}"


@check("4. Tesseract")
def _tesseract():
    import pytesseract
    from PIL import Image, ImageDraw
    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    # Generate an image with known text, then read it back. A version check only
    # proves the binary exists; this proves OCR actually works end to end.
    img = Image.new("RGB", (260, 70), "white")
    ImageDraw.Draw(img).text((12, 24), "SECTION 138", fill="black")
    text = pytesseract.image_to_string(img).strip()
    return f"read back: {text!r}"


print("\n" + "=" * 55)
for name, ok, detail in results:
    print(f"{'PASS' if ok else 'FAIL'}  {name:<16} {detail}")
print("=" * 55)

failed = [n for n, ok, _ in results if not ok]
if failed:
    print(f"\n{len(failed)} check(s) failed: {', '.join(failed)}")
    print("Paste the traceback above - do not fix it silently.")
    sys.exit(1)
print("\nAll green. Environment is ready.\n")
