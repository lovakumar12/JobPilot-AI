"""Integration tests for Tier 2 Playwright form-filler and Agent C auto-apply APIs."""

from collections.abc import Generator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from fastapi.testclient import TestClient
import pytest

from app.services.apply import PlaywrightFormFiller
from tests.conftest import TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD
from tests.integration.test_candidate_vault import _build_minimal_pdf


class _TestFormHandler(BaseHTTPRequestHandler):
    """Minimal local HTTP server simulating public ATS forms and manual gates."""

    last_submission_body: bytes = b""

    def log_message(self, format, *args) -> None:
        return

    def do_GET(self) -> None:
        pages = {
            "/apply-clean": """
                <html><body>
                  <h1>Apply to Acme AI</h1>
                  <form action="/submit-clean" method="post" enctype="multipart/form-data">
                    <label for="fname">First Name</label>
                    <input id="fname" name="first_name" type="text" required />
                    <label for="lname">Last Name</label>
                    <input id="lname" name="last_name" type="text" required />
                    <label for="email">Email</label>
                    <input id="email" name="email" type="email" required />
                    <label for="notice">Notice Period</label>
                    <input id="notice" name="notice_period" type="text" required />
                    <label for="resume">Resume</label>
                    <input id="resume" name="resume" type="file" required />
                    <button type="submit">Submit Application</button>
                  </form>
                </body></html>
            """,
            "/apply-captcha": """
                <html><body>
                  <form action="/submit-clean" method="post">
                    <input name="email" type="email" required />
                    <div class="g-recaptcha" data-sitekey="test-key"></div>
                    <button type="submit">Submit</button>
                  </form>
                </body></html>
            """,
            "/apply-login": """
                <html><body>
                  <h2>Sign in to apply</h2>
                  <form action="/login" method="post">
                    <input name="username" type="text" required />
                    <input name="password" type="password" required />
                    <button type="submit">Sign In</button>
                  </form>
                </body></html>
            """,
            "/apply-unmapped": """
                <html><body>
                  <form action="/submit-clean" method="post">
                    <label for="email">Email</label>
                    <input id="email" name="email" type="email" required />
                    <label for="secret_code">Employee Referral Code</label>
                    <input id="secret_code" name="referral_code_unknown" type="text" required />
                    <button type="submit">Submit</button>
                  </form>
                </body></html>
            """,
        }
        html = pages.get(self.path)
        if html is None:
            self.send_response(404)
            self.end_headers()
            return
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        _TestFormHandler.last_submission_body = self.rfile.read(length)
        resp_html = b"<html><body><h1>Thank you for applying! Application received.</h1></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(resp_html)))
        self.end_headers()
        self.wfile.write(resp_html)


@pytest.fixture
def local_form_server() -> Generator[str, None, None]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _TestFormHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_playwright_form_filler_submits_clean_and_aborts_on_gates(local_form_server: str) -> None:
    filler = PlaywrightFormFiller(headless=True)
    mapped = {
        "first_name": "Priya",
        "last_name": "Nair",
        "email": "priya@example.com",
        "notice_period": "30 days",
    }
    pdf_bytes = _build_minimal_pdf(["Priya Nair", "Python AI Engineer"])

    # 1. Clean public form submits & verifies confirmation
    clean_res = filler.submit_form(
        job_url=f"{local_form_server}/apply-clean",
        mapped_fields=mapped,
        saved_qa={},
        resume_filename="priya_resume.pdf",
        resume_bytes=pdf_bytes,
    )
    assert clean_res.status == "SUBMITTED"
    assert b"Priya" in _TestFormHandler.last_submission_body
    assert b"priya_resume.pdf" in _TestFormHandler.last_submission_body

    # 2. CAPTCHA gate aborts cleanly without bypassing
    captcha_res = filler.submit_form(
        job_url=f"{local_form_server}/apply-captcha",
        mapped_fields=mapped,
        saved_qa={},
        resume_filename="priya_resume.pdf",
        resume_bytes=pdf_bytes,
    )
    assert captcha_res.status == "MANUAL_ACTION_REQUIRED"
    assert "captcha" in captcha_res.blocker_reason.lower()

    # 3. Login wall aborts cleanly
    login_res = filler.submit_form(
        job_url=f"{local_form_server}/apply-login",
        mapped_fields=mapped,
        saved_qa={},
        resume_filename="priya_resume.pdf",
        resume_bytes=pdf_bytes,
    )
    assert login_res.status == "MANUAL_ACTION_REQUIRED"
    assert "login" in login_res.blocker_reason.lower()

    # 4. Unmapped required field aborts cleanly before submit
    unmapped_res = filler.submit_form(
        job_url=f"{local_form_server}/apply-unmapped",
        mapped_fields=mapped,
        saved_qa={},
        resume_filename="priya_resume.pdf",
        resume_bytes=pdf_bytes,
    )
    assert unmapped_res.status == "MANUAL_ACTION_REQUIRED"
    assert "Employee Referral Code" in unmapped_res.blocker_reason


def test_auto_apply_toggle_batch_submission_and_manual_confirmation(client: TestClient) -> None:
    headers = _auth_headers(client)

    pdf_bytes = _build_minimal_pdf(["Priya Nair", "priya@example.com", "3 years experience", "Python FastAPI LangGraph"])
    assert (
        client.post(
            "/api/v1/candidate/resumes",
            headers=headers,
            files={"file": ("priya.pdf", pdf_bytes, "application/pdf")},
            data={"version_label": "v1"},
        ).status_code
        == 201
    )
    assert (
        client.put(
            "/api/v1/candidate/vault",
            headers=headers,
            json={
                "full_name": "Priya Nair",
                "email": "priya@example.com",
                "phone": "+91 99999 00000",
                "location": "Bengaluru, India",
                "years_of_experience": 3.0,
                "work_authorization": "Authorized in India",
                "notice_period": "30 days",
                "willing_to_relocate": True,
                "skills": [
                    {"skill_name": "Python", "category": "language"},
                    {"skill_name": "FastAPI", "category": "framework"},
                    {"skill_name": "LangGraph", "category": "ml_ai"},
                ],
                "is_verified": True,
            },
        ).status_code
        == 200
    )

    # Discover & match mock jobs
    assert (
        client.post(
            "/api/v1/search/runs",
            headers=headers,
            json={
                "titles": ["AI Engineer", "GenAI Engineer", "LLM Engineer"],
                "locations": ["Bengaluru", "Hyderabad", "Pune", "Remote"],
                "include_mock": True,
                "run_sync": True,
            },
        ).status_code
        == 201
    )
    assert client.post("/api/v1/matching/run", headers=headers, json={}).status_code == 200

    # Batch prepare shortlist
    prep_resp = client.post(
        "/api/v1/applications/prepare-shortlist",
        headers=headers,
        json={"min_score": 55.0},
    )
    assert prep_resp.status_code == 200
    assert prep_resp.json()["prepared_count"] >= 2

    # When paused, batch auto-apply refuses with 409
    assert client.post("/api/v1/applications/auto-apply-batch", headers=headers).status_code == 409

    # Enable auto-apply -> run batch
    toggle_on = client.patch(
        "/api/v1/applications/auto-apply/toggle",
        headers=headers,
        json={"enabled": True},
    )
    assert toggle_on.status_code == 200
    assert toggle_on.json()["auto_apply_enabled"] is True

    batch_resp = client.post("/api/v1/applications/auto-apply-batch", headers=headers)
    assert batch_resp.status_code == 200
    batch_data = batch_resp.json()
    assert batch_data["submitted_or_confirmed"] >= 1

    # Verify daily counter incremented
    status_after = client.get("/api/v1/applications/auto-apply/status", headers=headers).json()
    assert status_after["submitted_today"] == batch_data["submitted_or_confirmed"]

    # Manual-only job can be marked submitted manually after user applies
    all_apps = client.get("/api/v1/applications", headers=headers).json()
    manual_apps = [a for a in all_apps if a["status"] == "MANUAL_ACTION_REQUIRED"]
    if manual_apps:
        m_id = manual_apps[0]["id"]
        mark_resp = client.post(
            f"/api/v1/applications/{m_id}/mark-manual-submitted",
            headers=headers,
            json={"confirmation_ref": "LI-MANUAL-42", "notes": "Submitted on LinkedIn"},
        )
        assert mark_resp.status_code == 200
        assert mark_resp.json()["summary"]["status"] == "SUBMITTED"
        assert mark_resp.json()["summary"]["confirmation_ref"] == "LI-MANUAL-42"
