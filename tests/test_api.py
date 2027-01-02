"""HTTP behaviour: bad uploads, limits, job lifecycle. The LLM parts are stubbed."""


import pymupdf
import pytest
from fastapi.testclient import TestClient

from src import storage
from src.api import limits, main
from src.config import settings
from src.ingest.extractor import CaseMetadata
from src.llm import router



@pytest.fixture
def client(monkeypatch):
    limits.reset()
    monkeypatch.setattr(settings, "s3_bucket", "")  # never touch a real bucket
    monkeypatch.setattr(main, "extract_metadata",
                        lambda text: CaseMetadata(case_title="X v. Y", case_facts="facts", issues=["i"]))
    monkeypatch.setattr(main, "run_brief", lambda **kw: kw["on_event"]({"node": "counsel"}) or {"side": kw["side"]})
    return TestClient(main.app)


def pdf_bytes(pages=1, **save):
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page().insert_textbox(pymupdf.Rect(50, 50, 500, 700), "The facts of this case are set out here. " * 20)
    return doc.tobytes(**save)


def upload(client, data, name="case.pdf"):
    return client.post("/ingest", files={"file": (name, data, "application/pdf")})


def test_upload_then_brief(client):
    job = client.get(f"/jobs/{upload(client, pdf_bytes()).json()['job_id']}").json()
    assert job["status"] == "done" and job["result"]["case_title"] == "X v. Y"

    res = client.post("/brief", json={"case_id": job["result"]["case_id"], "side": "respondent"})
    assert res.status_code == 202
    done = client.get(f"/jobs/{res.json()['job_id']}").json()
    assert done["status"] == "done" and done["result"]["side"] == "respondent"
    assert done["events"] == [{"node": "counsel"}]


@pytest.mark.parametrize("data, status", [
    (b"hello", 415),
    (b"%PDF-1.7 garbage", 422),
    (pdf_bytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"), 422),
    (pdf_bytes(settings.max_pages + 1), 413),
    (b"%PDF-" + b"0" * (settings.max_upload_mb * 1024 * 1024), 413),
], ids=["not a pdf", "damaged", "password", "too many pages", "too large"])
def test_bad_uploads_are_refused(client, data, status):
    assert upload(client, data).status_code == status


def test_uploaded_file_is_deleted(client, monkeypatch):
    seen = []
    real = main.parse_pdf
    monkeypatch.setattr(main, "parse_pdf", lambda p: seen.append(p) or real(p))
    upload(client, pdf_bytes())
    assert seen and not seen[0].exists()


def test_upload_is_stored_in_s3_without_its_name(client, monkeypatch):
    puts = []

    class FakeS3:
        def put_object(self, **kw):
            puts.append(kw)

    monkeypatch.setattr(settings, "s3_bucket", "my-bucket")
    monkeypatch.setattr(storage.boto3, "client", lambda *a, **kw: FakeS3())
    data = pdf_bytes()
    upload(client, data, name="Sharma divorce.pdf")
    assert puts[0]["Bucket"] == "my-bucket" and puts[0]["Body"] == data
    assert puts[0]["Key"].startswith("uploads/") and "Sharma" not in puts[0]["Key"]


def test_a_failed_save_is_reported_not_hidden(client, monkeypatch):
    def boom(path):
        raise RuntimeError("AccessDenied when calling the PutObject operation: arn:aws:iam::123")
    monkeypatch.setattr(main, "save_pdf", boom)
    job = client.get(f"/jobs/{upload(client, pdf_bytes()).json()['job_id']}").json()
    assert job["status"] == "failed" and "stored" in job["error"] and "123" not in job["error"]


def test_unknown_ids_are_404(client):
    assert client.get("/jobs/nope").status_code == 404
    assert client.post("/brief", json={"case_id": "nope"}).status_code == 404
    assert client.get("/demo/nope").status_code == 404
    assert client.get("/demo/..%2f..%2fsecrets").status_code == 404


def test_hourly_limit_per_ip(client, monkeypatch):
    monkeypatch.setattr(settings, "hourly_limit_per_ip", 2)
    codes = [upload(client, pdf_bytes()).status_code for _ in range(3)]
    assert codes == [202, 202, 429]


def test_daily_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "daily_ingest_limit", 1)
    assert [upload(client, pdf_bytes()).status_code for _ in range(2)] == [202, 429]


def test_failures_give_a_plain_message_without_internals(client, monkeypatch):
    def boom(text):
        raise RuntimeError("Error 429 rate limit for org_secret123")
    monkeypatch.setattr(main, "extract_metadata", boom)
    job = client.get(f"/jobs/{upload(client, pdf_bytes()).json()['job_id']}").json()
    assert job["status"] == "failed" and "limit" in job["error"] and "secret" not in job["error"]


def test_ask_retries_a_malformed_reply_once(monkeypatch):
    """The second prompt must differ, or the cache would replay the same bad reply."""
    prompts = []

    class Fake:
        def with_structured_output(self, schema, include_raw):
            return self

        def invoke(self, prompt):
            prompts.append(prompt)
            good = len(prompts) == 2
            return {"parsed": "ok" if good else None, "parsing_error": None if good else "bad json"}

    monkeypatch.setattr(router, "get_llm", lambda tier: Fake())
    assert router.ask("fast", object, "question") == "ok"
    assert prompts[0] != prompts[1] and "bad json" in prompts[1]


def test_oversized_prompts_are_refused_before_they_cost_anything():
    with pytest.raises(ValueError, match="too long"):
        router.ask("fast", object, "x" * (settings.max_input_tokens * 4))
