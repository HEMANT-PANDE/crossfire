"""The HTTP layer: start long work, report on it, hand back the result.

WHY JOBS: a brief takes a minute or more. Holding an HTTP request open that long
gives the user a blank screen and gets cut off by most proxies. So POST returns a
job_id at once and the UI polls it, which also gives us live progress for free.

KNOWN LIMIT: jobs and cases live in a dict. They vanish on restart and only work
with ONE worker process. Good enough for a demo; the upgrade is a jobs table.

Run:  uvicorn src.api.main:app --port 8000
"""

import json
import logging
import re
import tempfile
import uuid
from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Literal

import pymupdf
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.agents.graph import run_brief
from src.api.limits import spend
from src.config import settings
from src.ingest.extractor import extract_metadata
from src.ingest.parser import parse_pdf
from src.retrieval.store import _client
from src.storage import save_pdf

log = logging.getLogger("crossfire")
DEMO_DIR = Path("demo")
MAX_KEPT = 200  # oldest jobs and cases are forgotten beyond this

app = FastAPI(title="Crossfire")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

_jobs: OrderedDict[str, dict] = OrderedDict()
_cases: OrderedDict[str, dict] = OrderedDict()
# One brief at a time. Two would share one per-minute token allowance and both
# would spend their time waiting for it.
_graph_lock = Lock()


def _remember(store: OrderedDict, value: dict) -> str:
    key = uuid.uuid4().hex
    store[key] = value
    while len(store) > MAX_KEPT:
        store.popitem(last=False)
    return key


def _friendly(exc: Exception) -> str:
    """Users get a sentence they can act on. The log gets the traceback."""
    text = str(exc).lower()
    if "429" in text or "rate limit" in text or "quota" in text or "throttl" in text:
        return "The AI service is at its limit right now. Try a sample case, or come back later."
    if "putobject" in text or "credentials" in text or "bucket" in text:
        return "Your file could not be stored, so it was not processed. Please try again later."
    if "qdrant" in text or "connection" in text or "connect" in text:
        return "A service Crossfire depends on is unreachable. Please try again shortly."
    return "Something went wrong while processing this case. Please try again."


def _run(job_id: str, work) -> None:
    job = _jobs[job_id]
    job["status"] = "running"
    try:
        job["result"] = work(job)
        job["status"] = "done"
    except ValueError as exc:  # raised by us, already written for the user
        job.update(status="failed", error=str(exc))
    except Exception as exc:
        log.exception("job %s failed", job_id)
        job.update(status="failed", error=_friendly(exc))


def _new_job(kind: str) -> str:
    return _remember(_jobs, {"kind": kind, "status": "queued", "events": [], "result": None, "error": None})


def _ip(request: Request) -> str:
    """Caller's address. Behind a proxy, run uvicorn with --proxy-headers so this is
    the real one; reading X-Forwarded-For here would let anyone fake it.
    Some servers give no address at all: those callers share one bucket."""
    return request.client.host if request.client else "unknown"


# --- ingest ------------------------------------------------------------------

def _ingest(path: Path, filename: str) -> dict:
    try:
        doc = parse_pdf(path)
        # A failed save fails the job. Carrying on would lose the file silently.
        save_pdf(path)
    finally:
        path.unlink(missing_ok=True)  # confidential: no copy stays on this machine
    if len(doc.text.strip()) < 200:
        raise ValueError("No readable text was found in this PDF, even after OCR.")

    case = {
        "filename": filename,
        "pages": len(doc.pages),
        "ocr_pages": doc.ocr_page_count,
        **extract_metadata(doc.text).model_dump(),
    }
    if not case["case_facts"].strip():
        raise ValueError("No case facts were found. Is this a petition, complaint or judgment?")
    # The case is NOT added to the judgment library. If it were, the agents could
    # cite the user's own filing back at them as precedent.
    return {"case_id": _remember(_cases, case), **case}


@app.post("/ingest", status_code=202)
def ingest(request: Request, background: BackgroundTasks, file: UploadFile = File(...)) -> dict:
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {settings.max_upload_mb} MB.")
    # Check the content, not the name or the Content-Type: both are chosen by the sender.
    if not data.startswith(b"%PDF-"):
        raise HTTPException(415, "Please upload a PDF file.")
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise HTTPException(422, "This PDF is password protected.")
            pages = pdf.page_count
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "This PDF is damaged and cannot be opened.")
    if not 0 < pages <= settings.max_pages:
        raise HTTPException(413, f"The PDF must have between 1 and {settings.max_pages} pages.")
    spend("ingest", _ip(request), settings.daily_ingest_limit)

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(data)
    job_id = _new_job("ingest")
    name = Path(file.filename or "case.pdf").name
    background.add_task(_run, job_id, lambda job: _ingest(Path(tmp.name), name))
    return {"job_id": job_id}


# --- brief -------------------------------------------------------------------

class BriefRequest(BaseModel):
    case_id: str
    side: Literal["petitioner", "respondent"] = "petitioner"
    position: str = Field(default="", max_length=500)


def _brief(case: dict, req: BriefRequest, job: dict) -> dict:
    job["status"] = "queued"
    with _graph_lock:
        job["status"] = "running"
        return run_brief(
            case_facts=case["case_facts"], issues=case["issues"], side=req.side,
            position=req.position.strip(), on_event=job["events"].append,
        )


@app.post("/brief", status_code=202)
def brief(req: BriefRequest, request: Request, background: BackgroundTasks) -> dict:
    case = _cases.get(req.case_id)
    if not case:
        raise HTTPException(404, "This case is no longer available. Please upload it again.")
    spend("brief", _ip(request), settings.daily_brief_limit)
    job_id = _new_job("brief")
    background.add_task(_run, job_id, lambda job: _brief(case, req, job))
    return {"job_id": job_id}


@app.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(404, "This job is no longer available. Please start again.")
    return job


# --- demo --------------------------------------------------------------------
# Saved results of real runs (scripts/build_demo.py). No quota, no waiting, and
# they still work when the providers are down.

@app.get("/demo")
def demo_list() -> list[dict]:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(DEMO_DIR.glob("*.json"))]
    return [{"id": c["id"], "title": c["case"]["case_title"], "summary": c["summary"]} for c in cases]


@app.get("/demo/{demo_id}")
def demo_case(demo_id: str) -> dict:
    path = DEMO_DIR / f"{demo_id}.json"
    # The id becomes a file name, so allow nothing that could leave the folder.
    if not re.fullmatch(r"[a-z0-9-]+", demo_id) or not path.exists():
        raise HTTPException(404, "No such sample case.")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict:
    try:
        ready = _client().count(settings.collection_name).count > 0
    except Exception:
        ready = False
    if not ready:
        raise HTTPException(503, "The judgment library is not available.")
    return {"status": "ok"}
